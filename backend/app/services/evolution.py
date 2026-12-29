"""Trace-driven improvements. Versions are inert until an administrator promotes one."""

from uuid import uuid4

from backend.app.agents.registry import (
    BASELINE,
    CATALOGUE,
    AgentRegistry,
    pointer_key,
    version_key,
    version_record,
)
from backend.app.agents.strategies import OPTIONS
from backend.app.core.errors import ConflictError, NotFoundError, PolicyDeniedError, ValidationError
from backend.app.repositories.base import get_repository
from backend.app.services.access import project_task
from backend.app.services.audit import AuditService, now_iso
from backend.app.services.evaluation import SUITE_VERSION, evaluate_versions
from backend.app.services.policy import PolicyEngine
from backend.app.services.retrieval import fingerprint


class EvolutionService:
    def __init__(self, repo=None, policy_engine=None, audit_service=None):
        self.repo = repo or get_repository()
        self.policy = policy_engine or PolicyEngine(self.repo)
        self.audit = audit_service or AuditService(self.repo)
        self.registry = AgentRegistry(self.repo)

    def _guard(self, p, action, resource):
        gate = self.policy.evaluate(p, "evolution." + action, resource, "evolution")
        if gate.decision != "ALLOW":
            raise PolicyDeniedError("An active runtime administrator is required")

    def _event(self, p, proposal, kind, details=None):
        return self.audit.event(
            "EVOLUTION_" + kind,
            p.principal_id,
            tenant_id=p.tenant_id,
            trace_id=proposal["trigger_trace_ids"][0],
            resource_id=proposal["target_id"],
            action="evolution." + kind.lower(),
            policy_decision="ALLOW",
            details={
                "proposal_id": proposal["proposal_id"],
                "candidate_version": proposal["candidate_version"],
                "parent_version": proposal["parent_version"],
                "content_hash": proposal["content_hash"],
                **(details or {}),
            },
        )

    def _get(self, p, proposal_id):
        proposal = self.repo.get("evolution_proposals", proposal_id)
        if not proposal or proposal["tenant_id"] != p.tenant_id:
            raise NotFoundError("Proposal unavailable")
        return proposal

    def _signal_content(self, p, signal):
        if not signal or signal.get("tenant_id") != p.tenant_id:
            return "The original signal is unavailable."
        if signal.get("task_id"):
            task = self.repo.get("tasks", signal["task_id"])
            if (
                not task
                or task.get("trace_id") != signal.get("trace_id")
                or project_task(self.repo, p, task).get("redacted")
            ):
                return "Operational details restricted to the requesting department."
        return signal["observed_output"]

    def _view(self, p, proposal):
        # Task feedback stays with its signal. Check the current reader on every projection,
        # including the response to a promotion, a rejection or a rollback.
        signal = self.repo.get("signals", proposal["signal_id"])
        return {**proposal, "failure_summary": self._signal_content(p, signal)}

    def signals(self, p):
        self._guard(p, "propose", "signals")
        rows = self.repo.list("signals", {"tenant_id": p.tenant_id})
        for row in rows:
            row["observed_output"] = self._signal_content(p, row)
            row["suggested_strategy"] = {
                "MISSING_SOP_REVISION_VALIDATION": "revision_check",
                "VERIFICATION_REVIEW": "record_index",
                "REVIEWER_FEEDBACK": "history_check",
                "TOOL_FAILURE": "freshness_priority",
            }.get(row["failure_type"], "revision_check")
            row["diagnosis"] = OPTIONS[row["suggested_strategy"]]["diagnosis"]
            row["active_controls"] = self.registry.version(p.tenant_id, row["agent_id"])["controls"]
        return sorted(rows, key=lambda r: r["created_at"], reverse=True)

    def list_proposals(self, p):
        self._guard(p, "evaluate", "proposals")
        rows = self.repo.list("evolution_proposals", {"tenant_id": p.tenant_id})
        return [
            self._view(p, row)
            for row in sorted(rows, key=lambda row: row["created_at"], reverse=True)
        ]

    def get_proposal(self, p, proposal_id):
        self._guard(p, "evaluate", proposal_id)
        proposal = self._get(p, proposal_id)
        active = self.registry.version(p.tenant_id, proposal["target_id"])
        return {**self._view(p, proposal), "active_version": active["version_id"]}

    def create_proposal(self, p, signal_id, strategy):
        self._guard(p, "propose", signal_id)
        signal = next((r for r in self.signals(p) if r["failure_id"] == signal_id), None)
        if not signal or not self.audit.list_events(
            trace_id=signal["trace_id"], tenant_id=p.tenant_id
        ):
            raise NotFoundError("An observed failure with a trace is required")
        if strategy not in OPTIONS or signal["agent_id"] not in CATALOGUE:
            raise ValidationError("Unregistered evolution target")
        target = signal["agent_id"]
        parent = self.registry.version(p.tenant_id, target)
        if parent["controls"].get(strategy):
            raise ConflictError("This change is already active")
        option = OPTIONS[strategy]
        proposal_id = f"evo_{uuid4().hex[:14]}"
        version = f"1.{len(parent['controls']) + 1}.{uuid4().hex[:6]}"
        prompt = parent["content"].rstrip() + "\n\n" + option["instruction"] + "\n"
        now = now_iso()
        artifact = version_record(
            p.tenant_id,
            target,
            version,
            prompt,
            {**parent["controls"], strategy: True},
            created_at=now,
            parent_version=parent["version_id"],
            parent_hash=parent["content_hash"],
            proposal_id=proposal_id,
        )
        proposal = {
            "tenant_id": p.tenant_id,
            "proposal_id": proposal_id,
            "signal_id": signal_id,
            "target_type": option["target_type"],
            "target_id": target,
            "strategy": strategy,
            "trigger_trace_ids": [signal["trace_id"]],
            "diagnosis": option["diagnosis"],
            "change_summary": option["name"],
            "parent_version": parent["version_id"],
            "parent_hash": parent["content_hash"],
            "parent_content": parent["content"],
            "candidate_content": prompt,
            "candidate_version": version,
            "content_hash": artifact["content_hash"],
            "status": "CANDIDATE_CREATED",
            "evaluation_status": "PENDING",
            "created_at": now,
            "created_by": p.principal_id,
        }
        key = ("evolution_proposals", proposal_id)
        self.audit.commit(
            {key: proposal, version_key(p.tenant_id, target, version): artifact},
            {key: None},
            self._event(p, proposal, "DIAGNOSED", {"signal_id": signal_id}),
            self._event(p, proposal, "CANDIDATE_CREATED"),
        )
        return self._view(p, proposal)

    def _save(self, p, prior, fields, kind, *, writes=None, checks=None, details=None):
        key = ("evolution_proposals", prior["proposal_id"])
        proposal = {**prior, **fields}
        proposal.pop("failure_summary", None)
        self.audit.commit(
            {key: proposal, **(writes or {})},
            {key: prior, **(checks or {})},
            self._event(p, proposal, kind, details),
        )
        return self._view(p, proposal)

    def _versions(self, p, proposal):
        target = proposal["target_id"]
        parent = self.registry.version(p.tenant_id, target, proposal["parent_version"])
        candidate = self.registry.version(p.tenant_id, target, proposal["candidate_version"])
        if (
            parent["content_hash"] != proposal["parent_hash"]
            or candidate["content_hash"] != proposal["content_hash"]
            or candidate["parent_hash"] != parent["content_hash"]
            or candidate["content"] != proposal["candidate_content"]
        ):
            raise ConflictError("The version chain changed. Create a fresh candidate.")
        return parent, candidate

    def evaluate_candidate(self, p, proposal_id):
        self._guard(p, "evaluate", proposal_id)
        proposal = self._get(p, proposal_id)
        if proposal["status"] != "CANDIDATE_CREATED":
            raise ConflictError("Only a new proposal can be evaluated")
        parent, candidate = self._versions(p, proposal)
        evidence = evaluate_versions(parent, candidate, proposal["strategy"], self.repo)
        passed = evidence["gate_passed"]
        return self._save(
            p,
            proposal,
            {
                "status": "AWAITING_APPROVAL" if passed else "REJECTED",
                "evaluation_status": "PASSED" if passed else "FAILED",
                "evaluation_evidence": evidence,
                "evaluation_hash": fingerprint([evidence, candidate["content_hash"]]),
            },
            "EVALUATED",
            details={
                "suite": SUITE_VERSION,
                "passed": evidence["passed"],
                "total": evidence["total"],
                "gate_passed": passed,
            },
        )

    def approve_and_promote(self, p, proposal_id, reason):
        self._guard(p, "promote", proposal_id)
        proposal = self._get(p, proposal_id)
        evidence = proposal.get("evaluation_evidence") or {}
        if (
            proposal["status"] != "AWAITING_APPROVAL"
            or not evidence.get("gate_passed")
            or evidence.get("suite_version") != SUITE_VERSION
            or not evidence.get("security_passed")
            or proposal.get("evaluation_hash") != fingerprint([evidence, proposal["content_hash"]])
        ):
            raise ConflictError("Current passing evaluation evidence is required")
        parent, candidate = self._versions(p, proposal)
        key = pointer_key(p.tenant_id, proposal["target_id"])
        old = self.repo.get(*key)
        if (old or {}).get("version_id", BASELINE) != parent["version_id"]:
            raise ConflictError("Another version was promoted. Evaluate a new candidate.")
        pointer = {
            "tenant_id": p.tenant_id,
            "version_id": candidate["version_id"],
            "agent_id": candidate["agent_id"],
            "updated_at": now_iso(),
        }
        return self._save(
            p,
            proposal,
            {
                "status": "PROMOTED",
                "approved_by": p.principal_id,
                "promoted_at": pointer["updated_at"],
                "approval_reason": reason,
            },
            "PROMOTED",
            writes={key: pointer},
            checks={key: old},
            details={"reason": reason},
        )

    def reject(self, p, proposal_id, reason):
        self._guard(p, "reject", proposal_id)
        proposal = self._get(p, proposal_id)
        if proposal["status"] not in {"CANDIDATE_CREATED", "AWAITING_APPROVAL"}:
            raise ConflictError("This proposal has already been decided")
        return self._save(
            p,
            proposal,
            {
                "status": "REJECTED",
                "rejected_by": p.principal_id,
                "rejected_at": now_iso(),
                "rejection_reason": reason,
            },
            "REJECTED",
            details={"reason": reason},
        )

    def rollback(self, p, version_id, target_id, rollback_to_version, reason):
        self._guard(p, "rollback", target_id)
        key = pointer_key(p.tenant_id, target_id)
        old = self.repo.get(*key)
        if not old or old["version_id"] != version_id or version_id == BASELINE:
            raise ConflictError("Only the currently active promoted version can be rolled back")
        active = self.registry.version(p.tenant_id, target_id, version_id)
        proposal = self._get(p, active["proposal_id"])
        parent, _ = self._versions(p, proposal)
        if proposal["status"] != "PROMOTED" or parent["version_id"] != rollback_to_version:
            raise ConflictError("Rollback must restore the immediate parent")
        return self._save(
            p,
            proposal,
            {
                "status": "ROLLED_BACK",
                "rolled_back_by": p.principal_id,
                "rolled_back_at": now_iso(),
                "rollback_reason": reason,
            },
            "ROLLED_BACK",
            writes={key: {**old, "version_id": parent["version_id"], "updated_at": now_iso()}},
            checks={key: old},
            details={"reason": reason},
        )
