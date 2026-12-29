"""Approval, receipt and terminal task state are one atomic operation."""

from backend.app.core.errors import ConflictError, NotFoundError, PolicyDeniedError, ValidationError
from backend.app.repositories.base import get_repository, tenant_key
from backend.app.services.access import (
    can_read_work,
    project_task,
    require_task,
    sources_visible,
    visible,
)
from backend.app.services.audit import AuditService, now_iso
from backend.app.services.highways import HighwayResolver
from backend.app.services.identity import IdentityService
from backend.app.services.planning import WorkPlan
from backend.app.services.policy import PolicyEngine
from backend.app.services.retrieval import fingerprint, memory_dependencies
from backend.app.services.workflow import event, expired, transition
from backend.app.tools.gateway import ToolGateway


class ApprovalService:
    def __init__(self, repo=None):
        self.repo = repo or get_repository()
        self.audit = AuditService(self.repo)
        self.policy = PolicyEngine(self.repo)
        self.tools = ToolGateway(self.repo, self.policy, self.audit)

    def _pair(self, p, approval_id):
        record = self.repo.get("approvals", approval_id)
        if not record or record["tenant_id"] != p.tenant_id:
            raise NotFoundError("Approval unavailable")
        task = require_task(self.repo, p, record["task_id"])
        if approval_id not in task["approvals"] or task["created_by"] != record["requested_by"]:
            raise ConflictError("Approval is not attached to the requested investigation")
        if record["status"] == "PENDING" and expired(record["expires_at"]):
            task = self.expire_if_needed(task)
            record = self.repo.get("approvals", approval_id)
        return record, task

    def expire_if_needed(self, task):
        if task["status"] != "AWAITING_APPROVAL":
            return task
        key = ("approvals", task["result"]["approval_id"])
        approval = self.repo.get(*key)
        if (
            not approval
            or approval.get("tenant_id") != task["tenant_id"]
            or approval["status"] != "PENDING"
            or not expired(approval["expires_at"])
        ):
            return task
        task_key = ("tasks", task["task_id"])
        updated, change = transition(
            self.audit,
            task,
            "EXPIRED",
            actor="system:expiry",
            result={**task["result"], "action_status": "APPROVAL_EXPIRED"},
        )
        try:
            self.audit.commit(
                {task_key: updated, key: {**approval, "status": "EXPIRED"}},
                {task_key: task, key: approval},
                change,
                event(
                    self.audit, task, "APPROVAL_EXPIRED", actor="system:expiry", resource_id=key[1]
                ),
            )
            return updated
        except ConflictError:
            return self.repo.get(*task_key)

    def _handoff(self, p, record, task):
        """Use the same read-only preconditions for a preview and a submitted approval."""
        checks = {}
        meta_key = ("graph_meta", tenant_key(p.tenant_id, "current"))
        meta = self.repo.get(*meta_key)
        if not meta or meta["version"] != task["route"]["graph_version"]:
            raise ConflictError("Routing changed after this draft. Request a new investigation.")
        checks[meta_key] = meta
        checks.update(memory_dependencies(self.repo, p, task))
        for identifier in (p.principal_id, task["created_by"]):
            principal_key = ("principals", identifier)
            checks[principal_key] = self.repo.get(*principal_key)
        identity = IdentityService(self.repo)
        owner = identity.get_principal(task["created_by"])
        supervisor = identity.get_principal(p.principal_id)
        if (
            not owner
            or not supervisor
            or supervisor.model_dump() != p.model_dump()
            or owner.credential_version != task["credential_version"]
            or not can_read_work(owner, task)
            or self.policy.evaluate(
                owner, record["action"], "tool:maintenance-request", task["purpose"]
            ).decision
            != "REQUIRE_APPROVAL"
        ):
            raise PolicyDeniedError("The originating work scope changed")
        route = HighwayResolver(self.repo).resolve_routes(
            p, task["task_id"], plan=WorkPlan.model_validate(task["plan"])
        )
        if (
            route["status"] != "RESOLVED"
            or "tool:maintenance-request" not in route["permitted_tools"]
            or project_task(self.repo, p, task).get("redacted")
            or project_task(self.repo, owner, task).get("redacted")
        ):
            raise PolicyDeniedError("The current policy does not permit this handoff")
        if (
            task["result"]["verification"]["verification_status"] != "PASSED"
            or fingerprint(task["result"]["work_package"]) != record["package_hash"]
        ):
            raise ConflictError("The verified draft changed. Request a new investigation.")
        return route, checks

    def view(self, p, approval_id, *, detail=True, permissions=None):
        record, task = self._pair(p, approval_id)
        readable = sources_visible(self.repo, p, task, permissions)
        can_decide = bool(
            readable
            and "supervisor" in p.roles
            and record["requested_by"] != p.principal_id
            and record["status"] == "PENDING"
            and task["status"] == "AWAITING_APPROVAL"
        )
        out = {
            **record,
            "can_decide": can_decide,
            "trace_id": task["trace_id"],
            "title": task["title"] if readable else "Restricted investigation",
            "owner_name": task["owner_name"],
            "redacted": not readable,
        }
        if not readable:
            out.pop("reason", None)
            out.pop("asset_id", None)
        elif detail:
            out["work_package"] = task["result"]["work_package"]
            out["evidence"] = task["result"]["retrieved_evidence"]
            out["verification"] = task["result"]["verification"]
            if can_decide:
                try:
                    self._handoff(p, record, task)
                except (PolicyDeniedError, ConflictError) as exc:
                    # A stale draft can still be rejected. The decision endpoint
                    # repeats the checks and commits against its own snapshot.
                    out["approval_blocker"] = exc.message
        return out

    def list(self, p):
        rows = self.repo.list("approvals", {"tenant_id": p.tenant_id})
        permissions = {}
        return [
            self.view(p, row["approval_id"], detail=False, permissions=permissions)
            for row in sorted(rows, key=lambda x: x["created_at"], reverse=True)
            if visible(p, self.repo.get("tasks", row["task_id"]))
        ]

    def decide(self, p, approval_id, verdict, reason):
        record, task = self._pair(p, approval_id)
        if record["status"] != "PENDING" or task["status"] != "AWAITING_APPROVAL":
            raise ConflictError("The review is no longer pending")
        reason = reason.strip()
        if len(reason) < 8 or verdict not in {"APPROVE", "REJECT"}:
            raise ValidationError("Provide a reason containing at least eight characters")
        auth = self.policy.evaluate(
            p,
            "maintenance_request.approve",
            "tool:maintenance-request",
            "approval",
            {**record, "approved": True},
        )
        if auth.decision != "ALLOW" or not can_read_work(p, task):
            self.audit.record_event(
                "APPROVAL_DENIED",
                p.principal_id,
                task_id=task["task_id"],
                trace_id=task["trace_id"],
                tenant_id=p.tenant_id,
                action="maintenance_request.approve",
                policy_decision="DENY",
                reason_code=auth.reason_code,
            )
            raise PolicyDeniedError(
                "A different supervisor in the same work scope must decide this request"
            )
        key, task_key = ("approvals", approval_id), ("tasks", task["task_id"])
        allowed = verdict == "APPROVE"
        result = {
            **task["result"],
            "action_status": "APPROVED_BY_SUPERVISOR" if allowed else "REJECTED_BY_SUPERVISOR",
        }
        changed = {
            **record,
            "decision": verdict,
            "reason": reason,
            "decided_by": p.principal_id,
            "decided_at": now_iso(),
            "status": "APPROVED" if allowed else "REJECTED",
        }
        writes, checks = {key: changed}, {key: record, task_key: task}
        events = [
            event(
                self.audit,
                task,
                "APPROVAL_DECIDED",
                actor=p.principal_id,
                action=record["action"],
                resource_id=approval_id,
                policy_decision="ALLOW",
                reason_code=auth.reason_code,
                details={
                    "decision": verdict,
                    "reason": reason,
                    "approval_id": approval_id,
                    "decision_id": auth.decision_id,
                },
            )
        ]
        if allowed:
            route, dependencies = self._handoff(p, record, task)
            checks.update(dependencies)
            receipt = self.tools.simulated_submission(task, record, p, reason)
            result["simulated_maintenance_execution"] = receipt
            writes["maintenance_requests", receipt["request_id"]] = receipt
            in_progress, start = transition(self.audit, task, "EXECUTING", actor=p.principal_id)
            updated, end = transition(
                self.audit, in_progress, "COMPLETED", actor=p.principal_id, result=result
            )
            events.extend(
                [
                    start,
                    event(
                        self.audit,
                        task,
                        "TOOL_SIMULATED",
                        actor=p.principal_id,
                        action=record["action"],
                        resource_id="tool:maintenance-request",
                        policy_decision="ALLOW",
                        details={
                            "request_id": receipt["request_id"],
                            "approval_id": approval_id,
                            "decision_id": receipt["policy_decision_id"],
                            "route_id": route["route_id"],
                        },
                    ),
                    end,
                ]
            )
        else:
            reviewer_key = ("principals", p.principal_id)
            checks[reviewer_key] = self.repo.get(*reviewer_key)
            current = IdentityService(self.repo).get_principal(p.principal_id)
            if not current or current.model_dump() != p.model_dump():
                raise PolicyDeniedError("The reviewer account changed. Sign in again.")
            updated, stop = transition(
                self.audit, task, "CANCELLED", actor=p.principal_id, result=result
            )
            events.append(stop)
        writes[task_key] = updated
        self.audit.commit(writes, checks, *events)
        return self.view(p, approval_id)
