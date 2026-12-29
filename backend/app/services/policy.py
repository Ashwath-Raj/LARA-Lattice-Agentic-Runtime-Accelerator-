"""Server-side authorization shared by discovery, delegation, retrieval and tools."""

from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

from backend.app.core.config import settings
from backend.app.domain.models import PolicyDecision, PolicyDecisionEnum, Principal
from backend.app.repositories.base import get_repository, tenant_key

LEVELS = {"PUBLIC": 0, "INTERNAL": 1, "CONFIDENTIAL": 2, "RESTRICTED": 3}
CLEARANCE_MAP = {name.lower(): value for name, value in LEVELS.items()}
OPERATIONS = {"operator", "supervisor", "runtime_admin"}
WORK_PURPOSES = {"incident_investigation", "inspection_maintenance"}
MAINTENANCE = {
    "maintenance_request.execute",
    "maintenance_request.create_simulated",
    "maintenance_request.request",
    "maintenance_request.approve",
}
ROLE_PERMISSIONS = {
    "operator": {
        "task.create",
        "tool.calculate",
        "agent.execute",
        "maintenance_request.request",
        "feedback.submit",
        "file.upload",
        "audit.read.own",
        "sandbox.execute",
    },
    "supervisor": {
        "task.create",
        "tool.calculate",
        "agent.execute",
        "maintenance_request.request",
        "maintenance_request.approve",
        "feedback.submit",
        "file.upload",
        "audit.read.department",
        "sandbox.execute",
    },
    "runtime_admin": {
        "task.create",
        "tool.calculate",
        "agent.execute",
        "file.upload",
        "evolution.propose",
        "evolution.evaluate",
        "evolution.promote",
        "evolution.reject",
        "evolution.rollback",
        "graph.configure",
        "audit.read.full",
        "sandbox.execute",
        "feedback.submit",
    },
    "auditor": {"audit.read.full"},
}


def read_action(source_id):
    return "memory.read" if source_id.startswith("memory:") else "source.read"


def entitled(p, action):
    return any(action in ROLE_PERMISSIONS.get(role, ()) for role in p.roles)


def clearance(p):
    return LEVELS.get(str(p.attributes.get("clearance", "")).upper(), -1)


def valid_subject(p):
    return bool(
        p
        and p.principal_id
        and p.tenant_id
        and p.roles
        and clearance(p) >= 1
        and p.attributes.get("department")
        and p.attributes.get("project")
        and p.attributes.get("employment_status") == "active"
    )


def matches_work(p, row):
    return (
        p.tenant_id == row.get("tenant_id")
        and p.attributes.get("department") == row.get("department")
        and p.attributes.get("project") == row.get("project")
    )


def active_tool_grant(repo, p, task, purpose):
    """A route grants tool use only to its original owner for this live execution."""
    route = (task or {}).get("route") or {}
    if (
        not task
        or not valid_subject(p)
        or not matches_work(p, task)
        or task.get("created_by") != p.principal_id
        or task.get("credential_version") != p.credential_version
        or task.get("status") not in {"RETRIEVING", "DELEGATING", "VERIFYING"}
        or clearance(p) < LEVELS.get(task.get("classification"), 100)
        or purpose not in WORK_PURPOSES
        or task["purpose"] != purpose
        or route.get("purpose") != purpose
        or route.get("task_id") != task["task_id"]
        or route.get("principal_id") != p.principal_id
        or route.get("status") != "RESOLVED"
        or datetime.fromisoformat(task["deadline"]) <= datetime.now(UTC)
    ):
        return False
    meta = repo.get("graph_meta", tenant_key(p.tenant_id, "current"))
    return bool(
        meta
        and meta.get("tenant_id") == p.tenant_id
        and meta.get("version")
        and route.get("graph_version") == meta["version"]
    )


def scope_key(project, department):
    return sha256(f"{len(project)}:{project}{department}".encode()).hexdigest()


def graph_gate(p, record, purpose):
    """Neither an edge nor a node can independently confer access."""
    if not record or record.get("tenant_id") != p.tenant_id:
        return "UNAVAILABLE"
    if record.get("node_id") == "tool:goboxd-sandbox" and settings.GOBOXD_KILL_SWITCH:
        return "UNAVAILABLE"
    if not set(p.roles).intersection(record.get("allowed_roles") or ()):
        return "ROLE_NOT_ENTITLED"
    if purpose not in (record.get("purposes") or ()):
        return "PURPOSE_MISMATCH"
    if clearance(p) < LEVELS.get(record.get("classification", "INTERNAL"), 100):
        return "INSUFFICIENT_SECURITY_CLEARANCE"
    if "node_id" in record and not record.get("classification"):
        return "UNKNOWN_CLASSIFICATION"
    if record.get("project") and record["project"] != p.attributes.get("project"):
        return "PROJECT_MISMATCH"
    if record.get("department") and record["department"] != p.attributes.get("department"):
        return "DEPARTMENT_MISMATCH"
    if "work_scopes" in record:
        scope = scope_key(p.attributes["project"], p.attributes["department"])
        if scope not in record["work_scopes"] or (
            "scope_manifests" in record and scope not in record["scope_manifests"]
        ):
            return "WORK_SCOPE_UNAVAILABLE"
    if record.get("status") != "ACTIVE" or not record.get("enabled", True):
        return "RESOURCE_NOT_ACTIVE"
    if record.get("available") is False:
        return "UNAVAILABLE"
    return None


class PolicyEngine:
    def __init__(self, repo=None):
        self.repo = repo or get_repository()

    def evaluate(
        self,
        principal: Principal | None,
        action: str,
        resource_id: str,
        purpose: str,
        context: dict | None = None,
    ) -> PolicyDecision:
        p, ctx = principal, context or {}

        def result(decision, reason, policy_id="POL-BOUNDARY-001"):
            return PolicyDecision(
                decision=decision,
                policy_id=policy_id,
                reason_code=reason,
                decision_id=f"pdec_{uuid4().hex[:16]}",
                evaluated_at=datetime.now(UTC).isoformat(),
                principal_id=p.principal_id if p else None,
                resource_id=resource_id,
                action=action,
            )

        def deny(reason):
            return result("DENY", reason)

        if not valid_subject(p):
            return deny("PRINCIPAL_MISSING_FAIL_CLOSED")
        if action == "equipment.control" or resource_id == "tool:equipment-control":
            return result(
                "DENY", "CONSTITUTIONAL_PROHIBITION_NO_PHYSICAL_ACTUATION", "POL-CONST-001"
            )
        if ctx.get("tenant_id", p.tenant_id) != p.tenant_id:
            return deny("TENANT_BOUNDARY_MISMATCH")
        if (
            not purpose
            or not resource_id
            or len(resource_id) > 180
            or "|" in resource_id
            or "/" in resource_id
        ):
            return deny("INVALID_SCOPE")
        scope = ctx.get("delegation")
        if scope is not None:
            if (
                scope.tenant_id != p.tenant_id
                or scope.originating_principal_id != p.principal_id
                or scope.task_id != ctx.get("task_id")
                or scope.purpose != purpose
                or datetime.fromisoformat(scope.expires_at) <= datetime.now(UTC)
                or (
                    resource_id.startswith(("source:", "memory:"))
                    and resource_id not in scope.allowed_sources
                )
                or (resource_id.startswith("tool:") and resource_id not in scope.allowed_tools)
                or (resource_id.startswith("agent:") and resource_id != scope.agent_id)
            ):
                return deny("OUTSIDE_DELEGATION")
        if action in MAINTENANCE:
            if resource_id != "tool:maintenance-request" or purpose not in WORK_PURPOSES | {
                "approval"
            }:
                return deny("INVALID_ACTION_SCOPE")
            if not ctx.get("approved"):
                if action == "maintenance_request.approve" or not entitled(
                    p, "maintenance_request.request"
                ):
                    return deny("REQUEST_NOT_PERMITTED")
                return result(
                    "REQUIRE_APPROVAL",
                    "HIGH_RISK_ACTION_REQUIRES_SUPERVISOR_APPROVAL",
                    "POL-MAINT-001",
                )
            if not ctx.get("requested_by") or ctx["requested_by"] == p.principal_id:
                return deny("SEPARATION_OF_DUTIES_VIOLATION_SELF_APPROVAL")
            if not entitled(p, "maintenance_request.approve") or not matches_work(p, ctx):
                return deny("SUPERVISOR_SCOPE_REQUIRED")
            return result("ALLOW", "APPROVED_BY_AUTHORIZED_SUPERVISOR", "POL-MAINT-001")
        if action in {"task.create", "file.upload", "feedback.submit"}:
            if not entitled(p, action) or purpose not in WORK_PURPOSES:
                return deny("TASK_ROLE_OR_PURPOSE_DENIED")
            return result(
                "ALLOW",
                "PERMITTED_TASK_CREATION" if action == "task.create" else "ROLE_PERMISSION_GRANTED",
            )
        if action.startswith("evolution.") or action == "graph.configure":
            if not entitled(p, action) or purpose not in {"evolution", "administration"}:
                return deny("RUNTIME_ADMIN_REQUIRED")
            return result("ALLOW", "ADMIN_ACTION_PERMITTED", "POL-ADMIN-001")
        if action == "sandbox.execute":
            if (
                settings.GOBOXD_KILL_SWITCH
                or not settings.GOBOXD_PROGRAMS
                or not entitled(p, action)
                or resource_id != "tool:goboxd-sandbox"
                or purpose not in WORK_PURPOSES
                or not ctx.get("task_id")
                or scope is not None
            ):
                return deny("SANDBOX_EXECUTION_DENIED")
            task = self.repo.get("tasks", ctx["task_id"])
            if not active_tool_grant(self.repo, p, task, purpose) or resource_id not in task[
                "route"
            ].get("permitted_tools", []):
                return deny("SANDBOX_GRANT_REQUIRED")
            node = self.repo.get("graph_nodes", tenant_key(p.tenant_id, resource_id))
            if graph_gate(p, node, purpose):
                return deny("SANDBOX_UNAVAILABLE")
            return result("ALLOW", "SCOPED_SANDBOX_ACCESS")
        if action == "audit.read":
            if entitled(p, "audit.read.full"):
                return result("ALLOW", "AUDIT_SCOPE_GRANTED")
            return result("REDACT", "AUDIT_LIMITED_TO_WORK_SCOPE")
        if action == "tool.calculate":
            if resource_id != "tool:calculator-safe" or not entitled(p, action):
                return deny("TOOL_DENIED")
            if purpose == "calculation":
                purpose = "incident_investigation"
        node = ctx.get("node")
        if node is None:
            node = self.repo.get("graph_nodes", tenant_key(p.tenant_id, resource_id))
        if not node or node.get("node_id") != resource_id:
            return deny("RESOURCE_NOT_DISCOVERABLE")
        reason = graph_gate(p, node, purpose)
        if reason:
            if reason in {"RESOURCE_NOT_ACTIVE", "UNAVAILABLE"}:
                return deny(reason)
            return deny("RESOURCE_NOT_DISCOVERABLE")
        if scope and LEVELS[node["classification"]] > LEVELS[scope.max_risk_level.value]:
            return deny("OUTSIDE_DELEGATION")
        valid_actions = {
            "source": {"source.read", "source.access"},
            "workflow": {"workflow.access"},
            "agent": {"agent.access", "agent.execute"},
            "skill": {"skill.access"},
            "tool": {"tool.access", "tool.calculate"},
            "memory": {"memory.access", "memory.read"},
        }
        if action not in valid_actions.get(node.get("type"), ()):
            return deny("NO_MATCHING_ALLOW_RULE_FAIL_CLOSED")
        if action == "agent.execute" and not entitled(p, action):
            return deny("DELEGATION_DENIED")
        return result(PolicyDecisionEnum.ALLOW, "ROLE_AND_ATTRIBUTES_MATCH", "POL-NODE-ACCESS-001")
