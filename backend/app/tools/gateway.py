import hashlib
import re
import time
from datetime import UTC
from typing import Any

from backend.app.adapters.goboxd import GoboxdClient
from backend.app.core.config import settings
from backend.app.core.errors import (
    ConflictError,
    NotFoundError,
    PolicyDeniedError,
    SandboxError,
    ValidationError,
)
from backend.app.domain.models import PolicyDecisionEnum, Principal
from backend.app.repositories.base import get_repository
from backend.app.services.access import can_read_work, require_task
from backend.app.services.audit import AuditService
from backend.app.services.policy import PolicyEngine, active_tool_grant, entitled
from backend.app.services.workflow import expired


class ToolGateway:
    """Central governed gateway for all tool and sandbox execution."""

    def __init__(self, repo=None, policy_engine=None, audit_service=None, goboxd_client=None):
        self.repo = repo or get_repository()
        self.policy = policy_engine or PolicyEngine(self.repo)
        self.audit = audit_service or AuditService(self.repo)
        self.goboxd = goboxd_client or GoboxdClient()

    async def execute_sandbox(
        self,
        principal: Principal,
        task_id: str,
        language: str,
        source: str,
        source_filename: str | None = None,
        artifact_filename: str | None = None,
        flags: list[str] | None = None,
        tests: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        if settings.GOBOXD_KILL_SWITCH:
            raise PolicyDeniedError("Sandbox execution is disabled", code="KILL_SWITCH_ACTIVE")
        task = require_task(self.repo, principal, task_id)
        if not can_read_work(principal, task):
            raise PolicyDeniedError("Current task access required")
        decision = self.policy.evaluate(
            principal=principal,
            action="sandbox.execute",
            resource_id="tool:goboxd-sandbox",
            purpose=task["purpose"],
            context={"task_id": task_id},
        )
        if decision.decision != PolicyDecisionEnum.ALLOW:
            self.audit.record_event(
                event_type="SANDBOX_EXECUTION_DENIED",
                tenant_id=principal.tenant_id,
                trace_id=task["trace_id"],
                principal_id=principal.principal_id,
                task_id=task_id,
                action="sandbox.execute",
                policy_decision=decision.decision.value,
                reason_code=decision.reason_code,
                details={"language": language},
            )
            raise PolicyDeniedError(f"Sandbox execution denied: {decision.reason_code}")

        # Only operator-registered programs may run on the separate host.
        if language not in settings.SANDBOX_ALLOWED_LANGUAGES:
            raise ValidationError(
                f"Language '{language}' is not in allowed sandbox languages: {settings.SANDBOX_ALLOWED_LANGUAGES}"
            )

        if len(source.encode("utf-8")) > 65536:  # 64 KB limit
            raise ValidationError("Source code exceeds maximum permitted size of 64 KB")

        # Tests validation: limit test count and input size
        tests = tests or [{"stdin": "", "expected_stdout": ""}]
        if len(tests) > 10:
            raise ValidationError(f"Test case count {len(tests)} exceeds maximum allowed of 10")
        for idx, t in enumerate(tests):
            if (
                not isinstance(t, dict)
                or set(t) - {"stdin", "expected_stdout"}
                or not all(isinstance(v, str) for v in t.values())
            ):
                raise ValidationError(f"Test case {idx} must be an object")
            stdin_val = t.get("stdin", "")
            if len(stdin_val.encode("utf-8")) > 32768:  # 32 KB limit
                raise ValidationError(
                    f"Test case {idx} stdin exceeds maximum allowed size of 32 KB"
                )
            if len(t.get("expected_stdout", "").encode("utf-8")) > 32768:
                raise ValidationError(
                    f"Test case {idx} expected_stdout exceeds maximum allowed size of 32 KB"
                )

        for filename in (source_filename, artifact_filename):
            if filename and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", filename):
                raise ValidationError("Use a simple filename of up to 128 characters")
        flags = flags or []
        allowed = {"-O0", "-O1", "-O2", "-O3", "-Wall", "-Wextra"}
        if language == "c":
            allowed.update({"-std=c99", "-std=c11", "-std=c17"})
        if language == "cpp":
            allowed.update({"-std=c++11", "-std=c++14", "-std=c++17", "-std=c++20"})
        if len(flags) > 12 or (flags and language == "py3") or not set(flags) <= allowed:
            raise ValidationError("Unsupported compiler options")
        digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
        content_hash = "sha256:" + digest
        if settings.GOBOXD_PROGRAMS.get(digest) != language:
            self.audit.record_event(
                "SANDBOX_EXECUTION_DENIED",
                principal.principal_id,
                tenant_id=principal.tenant_id,
                trace_id=task["trace_id"],
                task_id=task_id,
                action="sandbox.execute",
                policy_decision="DENY",
                reason_code="PROGRAM_NOT_REGISTERED",
                details={"language": language, "content_hash": content_hash},
            )
            raise PolicyDeniedError("Only registered sandbox programs may run")

        payload: dict[str, Any] = {"language": language, "source": source, "tests": tests}
        if source_filename:
            payload["source_filename"] = source_filename
        if artifact_filename:
            payload["artifact_filename"] = artifact_filename

        # Server-enforced limits (client cannot elevate)
        payload["run"] = {
            "limits": {
                "wall_time_s": min(settings.SANDBOX_MAX_WALL_TIME_S, 5),
                "memory_kb": min(settings.SANDBOX_MAX_MEMORY_KB, 524288),
                "max_processes": min(settings.SANDBOX_MAX_PROCESSES, 64),
            }
        }

        if language in {"c", "cpp"}:
            payload["build"] = {
                "flags": flags,
                "limits": {
                    "wall_time_s": min(settings.SANDBOX_MAX_WALL_TIME_S, 10),
                    "memory_kb": settings.SANDBOX_MAX_MEMORY_KB,
                    "max_processes": settings.SANDBOX_MAX_PROCESSES,
                },
            }

        start_time = time.monotonic()
        self.audit.record_event(
            "SANDBOX_REQUESTED",
            principal.principal_id,
            task_id=task_id,
            trace_id=task["trace_id"],
            tenant_id=principal.tenant_id,
            action="sandbox.execute",
            policy_decision="ALLOW",
            details={"language": language, "content_hash": content_hash},
        )
        try:
            result = await self.goboxd.execute_run(payload)
        except SandboxError:
            self.audit.record_event(
                "SANDBOX_FAILED",
                principal.principal_id,
                task_id=task_id,
                trace_id=task["trace_id"],
                tenant_id=principal.tenant_id,
                action="sandbox.execute",
            )
            raise
        duration_ms = int((time.monotonic() - start_time) * 1000)

        self.audit.record_event(
            event_type="SANDBOX_EXECUTION_COMPLETED",
            trace_id=task["trace_id"],
            tenant_id=principal.tenant_id,
            principal_id=principal.principal_id,
            task_id=task_id,
            action="sandbox.execute",
            resource_id="tool:goboxd-sandbox",
            policy_decision="ALLOW",
            reason_code="EXECUTION_ACCEPTED",
            details={
                "language": language,
                "content_hash": content_hash,
                "duration_ms": duration_ms,
                "status": result.get("status"),
            },
        )

        return {
            "status": result.get("status", "unknown"),
            "build": result.get("build"),
            "tests": result.get("tests", []),
            "content_hash": content_hash,
            "execution_time_ms": duration_ms,
        }

    def execute_calculator(
        self, principal: Principal, task_id: str, expression: str, *, task=None, scope=None
    ) -> dict[str, Any]:
        """Safe bounded arithmetic calculator using AST parsing and tree evaluation.
        Allows only numeric constants and basic binary/unary arithmetic operators (+, -, *, /).
        Rejects calls, variables, attributes, imports, and expressions > 200 chars.
        """
        if not isinstance(expression, str):
            raise ValidationError("Expected an arithmetic expression")
        decision = self.policy.evaluate(
            principal,
            "tool.calculate",
            "tool:calculator-safe",
            task["purpose"] if task else "calculation",
            {"task_id": task_id, "delegation": scope},
        )
        if decision.decision != PolicyDecisionEnum.ALLOW:
            raise PolicyDeniedError("Policy denied calculator access")

        if len(expression) > 200:
            raise ValidationError("Expression exceeds maximum allowed length of 200 characters")

        import ast
        import operator

        try:
            tree = ast.parse(expression.strip(), mode="eval")
        except SyntaxError:
            raise ValidationError("Invalid arithmetic expression syntax") from None

        allowed_operators = {
            ast.Add: operator.add,
            ast.Sub: operator.sub,
            ast.Mult: operator.mul,
            ast.Div: operator.truediv,
            ast.USub: operator.neg,
            ast.UAdd: operator.pos,
        }

        def eval_node(node):
            if isinstance(node, ast.Expression):
                return eval_node(node.body)
            elif isinstance(node, ast.Constant):
                if type(node.value) in (int, float):
                    return node.value
                raise ValidationError("Only numeric constants are allowed in calculation")
            elif isinstance(node, ast.BinOp):
                op_type = type(node.op)
                if op_type not in allowed_operators:
                    raise ValidationError(f"Operator {op_type.__name__} is not allowed")
                left = eval_node(node.left)
                right = eval_node(node.right)
                if op_type == ast.Div and right == 0:
                    raise ValidationError("Division by zero is undefined")
                return allowed_operators[op_type](left, right)
            elif isinstance(node, ast.UnaryOp):
                op_type = type(node.op)
                if op_type not in allowed_operators:
                    raise ValidationError(f"Unary operator {op_type.__name__} is not allowed")
                operand = eval_node(node.operand)
                return allowed_operators[op_type](operand)
            else:
                raise ValidationError(f"Disallowed AST element: {type(node).__name__}")

        import math

        try:
            res = eval_node(tree)
            if not math.isfinite(res) or abs(res) > 1e100:
                raise OverflowError()
        except (OverflowError, RecursionError):
            raise ValidationError("The arithmetic result is outside supported limits") from None
        if task:
            self.audit.record_event(
                "TOOL_EXECUTED",
                principal.principal_id,
                task_id=task_id,
                trace_id=task["trace_id"],
                tenant_id=principal.tenant_id,
                action="tool.calculate",
                resource_id="tool:calculator-safe",
                policy_decision=decision.decision,
                details={"decision_id": decision.decision_id, "result": res},
            )
        return {"expression": expression, "result": res, "status": "SUCCESS"}

    def list_tools(self, principal: Principal | None = None) -> list[dict[str, Any]]:
        """Return the catalog of declared tools with input schemas and risk classifications."""
        tools = [
            {
                "tool_id": "tool:calculator-safe",
                "name": "Safe Arithmetic Calculator",
                "description": "Bounded AST-parsed arithmetic evaluation (+, -, *, /).",
                "risk_level": "LOW",
                "execution_mode": "IN_PROCESS",
                "requires_approval": False,
                "input_schema": {"expression": "string"},
                "action": "tool.calculate",
            },
            {
                "tool_id": "tool:goboxd-sandbox",
                "name": "goboxd Linux Isolation Sandbox",
                "description": "Runs registered checks on a dedicated goboxd host within an authorised route.",
                "risk_level": "HIGH",
                "execution_mode": "REMOTE_SANDBOX",
                "requires_approval": False,
                "input_schema": {"language": "string", "source": "string", "tests": "array"},
                "action": "sandbox.execute",
            },
            {
                "tool_id": "tool:maintenance-request",
                "name": "Simulated Maintenance Request Connector",
                "description": "Drafts and executes simulated maintenance records. Requires Supervisor approval.",
                "risk_level": "CONSEQUENTIAL",
                "execution_mode": "SIMULATED_CONNECTOR",
                "requires_approval": True,
                "input_schema": {"task_id": "verified task with pending approval"},
                "action": "maintenance_request.create_simulated",
            },
            {
                "tool_id": "source.read_authorized",
                "name": "Authorized Knowledge Source Reader",
                "description": "Retrieves permission-filtered knowledge source records with cryptographic provenance.",
                "risk_level": "READ",
                "execution_mode": "IN_PROCESS",
                "requires_approval": False,
                "input_schema": {},
                "action": "source.read",
            },
            {
                "tool_id": "tool:equipment-control",
                "name": "Physical Equipment Actuator",
                "description": "Direct physical equipment control or shutdown. CONSTITUTIONALLY PROHIBITED.",
                "risk_level": "PROHIBITED",
                "execution_mode": "DISALLOWED",
                "requires_approval": False,
                "input_schema": {},
                "action": "equipment.control",
            },
        ]
        if not principal:
            return tools
        return [
            t
            for t in tools
            if (t["action"] == "source.read" and entitled(principal, "task.create"))
            or (
                t["action"] == "sandbox.execute"
                and not settings.GOBOXD_KILL_SWITCH
                and entitled(principal, "sandbox.execute")
                and self.policy.evaluate(
                    principal, "tool.access", t["tool_id"], "incident_investigation"
                ).decision
                == "ALLOW"
            )
            or self.policy.evaluate(
                principal, t["action"], t["tool_id"], "incident_investigation"
            ).decision
            != "DENY"
        ]

    def request_maintenance(self, task, principal, package):
        from datetime import datetime, timedelta
        from uuid import uuid4

        from backend.app.services.retrieval import fingerprint

        decision = self.policy.evaluate(
            principal,
            "maintenance_request.create_simulated",
            "tool:maintenance-request",
            task["purpose"],
        )
        if (
            decision.decision != "REQUIRE_APPROVAL"
            or task["status"] != "VERIFYING"
            or not task["request_maintenance"]
            or principal.principal_id != task["created_by"]
            or not package.get("evidence_ids")
            or package.get("verification_status") != "PASSED"
        ):
            raise PolicyDeniedError("The draft is not eligible for supervisor review")
        now = datetime.now(UTC)
        return {
            "approval_id": f"appr_{uuid4().hex[:16]}",
            "task_id": task["task_id"],
            "tenant_id": principal.tenant_id,
            "project": task["project"],
            "department": task["department"],
            "requested_by": task["created_by"],
            "action": "maintenance_request.create_simulated",
            "asset_id": package["asset_id"],
            "risk": "CONSEQUENTIAL",
            "is_simulated": True,
            "package_hash": fingerprint(package),
            "status": "PENDING",
            "created_at": now.isoformat(),
            "expires_at": (now + timedelta(seconds=settings.APPROVAL_TTL_SECONDS)).isoformat(),
            "policy_id": decision.policy_id,
            "reason_code": decision.reason_code,
            "decision_id": decision.decision_id,
        }

    def simulated_submission(self, task, approval, supervisor, reason):
        """Called by the approval transaction only. The caller atomically stores the receipt."""
        from backend.app.services.audit import now_iso
        from backend.app.services.retrieval import fingerprint

        decision = self.policy.evaluate(
            supervisor,
            "maintenance_request.create_simulated",
            "tool:maintenance-request",
            "approval",
            {**approval, "approved": True},
        )
        draft = task["result"]["work_package"]
        if (
            decision.decision != "ALLOW"
            or approval["status"] != "PENDING"
            or expired(approval["expires_at"])
            or task["status"] != "AWAITING_APPROVAL"
            or task["result"]["approval_id"] != approval["approval_id"]
            or task["tenant_id"] != supervisor.tenant_id
            or task["task_id"] != approval["task_id"]
            or task["created_by"] != approval["requested_by"]
            or task["result"]["verification"]["verification_status"] != "PASSED"
            or fingerprint(draft) != approval["package_hash"]
        ):
            raise PolicyDeniedError(
                "The reviewed work package is no longer eligible for submission"
            )
        return {
            "request_id": "sim_" + approval["approval_id"][5:],
            "tenant_id": supervisor.tenant_id,
            "task_id": task["task_id"],
            "trace_id": task["trace_id"],
            "status": "SIMULATED_SUCCESS",
            "label": "SIMULATED",
            "asset_id": draft["asset_id"],
            "approval_id": approval["approval_id"],
            "approved_by": supervisor.principal_id,
            "reason": reason,
            "executed_at": now_iso(),
            "package_hash": approval["package_hash"],
            "policy_decision_id": decision.decision_id,
        }

    async def execute_tool(
        self, tool_id, arguments=None, principal=None, task_id=None, parameters=None
    ):
        """Browser parameters never convey approval, identity or an execution grant."""
        args = arguments if arguments is not None else (parameters or {})
        if not principal:
            raise PolicyDeniedError()
        if tool_id in {"tool:equipment-control", "equipment.control"}:
            self.audit.record_event(
                "TOOL_DENIED",
                principal.principal_id,
                tenant_id=principal.tenant_id,
                action="equipment.control",
                policy_decision="DENY",
                reason_code="PHYSICAL_ACTUATION_UNSUPPORTED",
            )
            raise PolicyDeniedError(
                "Physical equipment control is unsupported", "CONSTITUTIONAL_PROHIBITION"
            )
        if not task_id:
            raise ValidationError("A task ID is required")
        task = require_task(self.repo, principal, task_id)
        if task["created_by"] != principal.principal_id or not can_read_work(principal, task):
            raise PolicyDeniedError("Tool access is limited to the task owner")
        if tool_id in {"tool:maintenance-request", "maintenance_request.create_simulated"}:
            if args or task["status"] != "AWAITING_APPROVAL":
                raise PolicyDeniedError("Only a verified draft can enter the approval queue")
            return {"status": "REQUIRE_APPROVAL", "approval_id": task["result"]["approval_id"]}
        if not active_tool_grant(self.repo, principal, task, task["purpose"]):
            self.audit.record_event(
                "TOOL_DENIED",
                principal.principal_id,
                tenant_id=principal.tenant_id,
                task_id=task_id,
                trace_id=task["trace_id"],
                action="tool.access",
                policy_decision="DENY",
                reason_code="INACTIVE_TASK_GRANT",
            )
            raise ConflictError("No active task delegation")
        if tool_id in {"tool:calculator-safe", "calculator.safe"}:
            if set(args) != {"expression"}:
                raise ValidationError("Supply only the arithmetic expression")
            if "tool:calculator-safe" not in task["route"]["permitted_tools"]:
                raise PolicyDeniedError()
            return self.execute_calculator(
                principal, task_id, args.get("expression", ""), task=task
            )
        if tool_id == "source.read_authorized":
            if args and args != {"query": task["prompt"]}:
                raise ValidationError("Retrieval is limited to the original task request")
            from backend.app.services.highways import HighwayResolver
            from backend.app.services.planning import WorkPlan

            return (
                HighwayResolver(self.repo, self.policy)
                .retrieve_evidence(
                    task["prompt"],
                    principal,
                    task_id=task_id,
                    trace_id=task["trace_id"],
                    route=task["route"],
                    plan=WorkPlan.model_validate(task["plan"]),
                    attachment_ids=task.get("attachment_ids", []),
                )
                .model_dump()
            )
        raise NotFoundError("Use the dedicated endpoint for authorised sandbox requests")
