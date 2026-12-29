"""Durable work plans, scoped specialist calls and human-controlled handoff."""

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Lock
from time import monotonic
from uuid import uuid4

from backend.app.adapters.models import ModelError, get_model_adapter, usage
from backend.app.agents.registry import AgentRegistry
from backend.app.agents.specialists import PROMPT_PROTOCOL, Specialists
from backend.app.agents.strategies import plan_for_version
from backend.app.core.config import settings
from backend.app.core.errors import ConflictError, LARAError, PolicyDeniedError, ValidationError
from backend.app.domain.models import DelegationScope
from backend.app.repositories.base import get_repository
from backend.app.services.access import can_read_work, require_task
from backend.app.services.attachments import owned_attachment, public_file
from backend.app.services.audit import AuditService, now_iso, request_context, trace_context
from backend.app.services.highways import HighwayResolver
from backend.app.services.identity import IdentityService
from backend.app.services.planning import AGENTS, WorkPlan, make_plan
from backend.app.services.policy import LEVELS, PolicyEngine, entitled, read_action
from backend.app.services.retrieval import fingerprint, memory_dependencies
from backend.app.services.workflow import RUNNING, event, expired, transition
from backend.app.tools.gateway import ToolGateway

logger = logging.getLogger("lara.runtime")


async def _invoke_specialist(specialists, task, agent, version, rules):
    usage.set(None)
    deadline = datetime.fromisoformat(task["deadline"]) - datetime.now(UTC)
    try:
        async with asyncio.timeout(max(0, deadline.total_seconds())):
            output = await specialists.run(agent, version, rules=rules)
    except TimeoutError:
        raise ModelError("Execution exceeded its deadline.", "TASK_EXPIRED") from None
    return output, usage.get()


class OrchestratorService:
    def __init__(
        self,
        repo=None,
        policy_engine=None,
        highway_resolver=None,
        audit_service=None,
        model_adapter=None,
    ):
        self.repo = repo or get_repository()
        self.policy = policy_engine or PolicyEngine(self.repo)
        self.highways = highway_resolver or HighwayResolver(self.repo, self.policy)
        self.audit = audit_service or AuditService(self.repo)
        self.model = model_adapter
        self.registry = AgentRegistry(self.repo)
        self.identity = IdentityService(self.repo)
        self.tools = ToolGateway(self.repo, self.policy, self.audit)
        self._scheduled: set[str] = set()
        self._lock = Lock()
        self._executor: ThreadPoolExecutor | None = None
        self.start_workers()

    def start_workers(self):
        with self._lock:
            if self._executor is None:
                self._executor = ThreadPoolExecutor(
                    max_workers=settings.LARA_MODEL_CONCURRENCY, thread_name_prefix="lara"
                )

    def stop_workers(self, *, wait=False):
        with self._lock:
            executor, self._executor = self._executor, None
        # Callbacks acquire the same lock when a pending item is cancelled.
        if executor is not None:
            executor.shutdown(wait=wait, cancel_futures=True)

    def schedule(self, task_id):
        # The durable queue is authoritative. Keep local backlog bounded and
        # avoid duplicate futures when multiple sweeps see the same queued row.
        with self._lock:
            executor = self._executor
            if executor is None or task_id in self._scheduled or len(self._scheduled) >= 64:
                return
            self._scheduled.add(task_id)

        def release(future):
            with self._lock:
                self._scheduled.discard(task_id)
            if not future.cancelled() and future.exception() is not None:
                logger.error("Execution worker stopped", extra={"task_id": task_id})

        try:
            executor.submit(self.execute_task_pipeline, task_id).add_done_callback(release)
        except RuntimeError:
            with self._lock:
                self._scheduled.discard(task_id)
            # A worker is shutting down. The next one can claim this queued record.

    def recover(self):
        # Another process may also see a queued item. Only one atomic PLANNING claim wins.
        pending = self.repo.tasks_in(RUNNING | {"AWAITING_APPROVAL"})
        for task in sorted(pending, key=lambda row: row["created_at"]):
            if (task.get("synthetic") and settings.production) or (
                task.get("tenant_id") == "demo-enterprise" and not settings.LARA_DEMO
            ):
                continue
            current = self.expire_if_needed(task)
            if current["status"] == "QUEUED":
                self.schedule(current["task_id"])

    async def maintain_queue(self):
        while True:
            await asyncio.sleep(30)
            try:
                await asyncio.to_thread(self.recover)
            except Exception as error:
                logger.error("Queue recovery interrupted (%s)", type(error).__name__)

    @staticmethod
    def _model_profile():
        # Bind queued work to its original destination. A configuration change or
        # another replica must never move an accepted local prompt to a hosted service.
        return fingerprint(
            {
                "provider": settings.LARA_MODEL_PROVIDER,
                "model": settings.LARA_MODEL,
                "url": settings.LARA_MODEL_BASE_URL,
                "vertex": [settings.GOOGLE_CLOUD_PROJECT, settings.VERTEX_AI_LOCATION]
                if settings.LARA_MODEL_PROVIDER == "vertex"
                else None,
                "classification": settings.LARA_MODEL_MAX_CLASSIFICATION,
                "protocol": PROMPT_PROTOCOL,
            }
        )

    def create_task(
        self,
        principal,
        prompt,
        title=None,
        incident_id=None,
        *,
        inspection_id=None,
        asset_id=None,
        purpose=None,
        request_maintenance=None,
        attachment_ids=None,
        previous=None,
        idempotency_key=None,
    ):
        ids = list(dict.fromkeys(attachment_ids or []))
        plan = make_plan(
            prompt,
            incident_id=incident_id,
            inspection_id=inspection_id,
            asset_id=asset_id,
            purpose=purpose,
            request_maintenance=request_maintenance,
            attachments=bool(ids),
        )
        decision = self.policy.evaluate(principal, "task.create", "task:root", plan.purpose)
        if decision.decision != "ALLOW":
            raise PolicyDeniedError("This identity cannot open investigations")
        if plan.proposed_actions and not entitled(principal, "maintenance_request.request"):
            raise PolicyDeniedError("Choose an investigation without a maintenance request")
        if len(ids) > 5 or len(prompt.strip()) < 10:
            raise ValidationError("Use at least 10 characters and no more than five reports")
        attachments = [public_file(owned_attachment(self.repo, principal, fid)) for fid in ids]
        task_id = f"tsk_{uuid4().hex[:16]}"
        now = datetime.now(UTC)
        task = {
            "task_id": task_id,
            "trace_id": f"trc_{uuid4().hex[:20]}",
            "request_id": request_context.get() or f"req_{uuid4().hex[:16]}",
            "created_by": principal.principal_id,
            "owner_name": principal.display_name,
            "tenant_id": principal.tenant_id,
            "project": principal.attributes["project"],
            "department": principal.attributes["department"],
            "credential_version": principal.credential_version,
            "model_profile": self._model_profile(),
            "classification": "INTERNAL",
            "synthetic": principal.synthetic
            or bool(self.highways.get_version(principal).get("synthetic")),
            "title": (title or "").strip()
            or f"{plan.incident_id or plan.inspection_id or plan.asset_id or 'Operational'} investigation",
            "prompt": prompt.strip(),
            "asset_id": plan.asset_id,
            "incident_id": plan.incident_id,
            "inspection_id": plan.inspection_id,
            "attachment_ids": ids,
            "attachments": attachments,
            "purpose": plan.purpose,
            "request_maintenance": bool(plan.proposed_actions),
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "deadline": (now + timedelta(seconds=settings.TASK_TIMEOUT_SECONDS)).isoformat(),
            "status": "QUEUED",
            "result": None,
            "approvals": [],
            "plan": plan.model_dump(),
            "attempt": previous["attempt"] + 1 if previous else 1,
            "previous_task_id": previous["task_id"] if previous else None,
        }
        key = ("tasks", task_id)
        writes, checks = {key: task}, {key: None}
        lineage = []
        if previous:
            checks["tasks", previous["task_id"]] = previous
            edits = [
                field
                for field in (
                    "prompt",
                    "title",
                    "incident_id",
                    "inspection_id",
                    "asset_id",
                    "request_maintenance",
                    "attachment_ids",
                )
                if task.get(field) != previous.get(field)
            ]
            lineage.append(
                event(
                    self.audit,
                    previous,
                    "FOLLOW_UP_CREATED",
                    actor=principal.principal_id,
                    action="task.revise" if edits else "task.retry",
                    request_id=task["request_id"],
                    details={
                        "next_task_id": task_id,
                        "changed_fields": edits,
                        "attempt": task["attempt"],
                    },
                )
            )
        if idempotency_key:
            request_key = (
                "task_requests",
                fingerprint([principal.tenant_id, principal.principal_id, idempotency_key]),
            )
            digest = fingerprint(
                [plan.model_dump(), task["prompt"], title, ids, task["previous_task_id"]]
            )
            writes[request_key] = {
                "task_id": task_id,
                "digest": digest,
                "tenant_id": principal.tenant_id,
            }
            checks[request_key] = None
        try:
            self.audit.commit(
                writes,
                checks,
                event(
                    self.audit,
                    task,
                    "TASK_CREATED",
                    action="task.create",
                    policy_decision=decision.decision,
                    reason_code=decision.reason_code,
                    details={
                        "attempt": task["attempt"],
                        "decision_id": decision.decision_id,
                        "purpose": plan.purpose,
                        "previous_task_id": task["previous_task_id"],
                    },
                ),
                *lineage,
            )
        except ConflictError:
            if not idempotency_key:
                raise
            prior = self.repo.get(*request_key)
            if not prior or prior["digest"] != digest:
                raise ConflictError("This request key belongs to another investigation") from None
            return require_task(self.repo, principal, prior["task_id"])
        self.schedule(task_id)
        return task

    def _save(self, task, status=None, *, events=(), writes=None, checks=None, **fields):
        key = ("tasks", task["task_id"])
        if status:
            updated, change = transition(self.audit, task, status, **fields)
            events = (change, *events)
        else:
            updated = {**task, "updated_at": now_iso(), **fields}
        if updated["status"] in RUNNING:
            # Each persisted stage renews the claim. An interrupted model invocation
            # may already have incurred usage. Never replay it without a fresh request.
            allowance = (
                settings.LARA_MODEL_TIMEOUT_SECONDS + 30 if updated.get("active_agent") else 90
            )
            updated["lease_expires_at"] = min(
                datetime.fromisoformat(updated["deadline"]),
                datetime.now(UTC) + timedelta(seconds=allowance),
            ).isoformat()
        else:
            updated.pop("lease_expires_at", None)
            updated.pop("worker_id", None)
        self.audit.commit({key: updated, **(writes or {})}, {key: task, **(checks or {})}, *events)
        return updated

    def _validate(self, task):
        if task.get("model_profile") != self._model_profile():
            raise ConflictError(
                "The model destination or profile changed. Review the destination before trying again.",
                "MODEL_PROFILE_CHANGED",
            )
        if expired(task["deadline"]):
            raise LARAError("This execution envelope expired.", "TASK_EXPIRED", 409)
        if self.repo.get("tasks", task["task_id"]) != task:
            raise ConflictError("Task changed during execution")
        p = self.identity.get_principal(task["created_by"])
        if (
            not p
            or not can_read_work(p, task)
            or p.credential_version != task["credential_version"]
            or self.policy.evaluate(p, "task.create", "task:root", task["purpose"]).decision
            != "ALLOW"
        ):
            raise PolicyDeniedError("The initiating identity or its work scope changed")
        if (
            task.get("route")
            and task["route"]["graph_version"] != self.highways.get_version(p)["version"]
        ):
            raise PolicyDeniedError("Routing changed during execution. Start a new investigation.")
        memory_dependencies(self.repo, p, task)
        return p

    def _scope(self, task, p, agent, version, parent=None, sources=None, tools=None):
        route = task["route"]
        if agent not in route["permitted_agents"]:
            raise PolicyDeniedError("The specialist is outside the selected route")
        scope = DelegationScope(
            delegation_id=f"del_{uuid4().hex[:12]}",
            parent_delegation_id=parent,
            originating_principal_id=p.principal_id,
            tenant_id=p.tenant_id,
            purpose=task["purpose"],
            task_id=task["task_id"],
            allowed_sources=[
                s for s in route["permitted_sources"] if sources is None or s in sources
            ],
            allowed_tools=[t for t in route["permitted_tools"] if t in (tools or [])],
            max_risk_level=task["classification"],
            expires_at=task["deadline"],
            agent_id=agent,
            agent_version=version["version_id"],
        )
        ctx = {"task_id": task["task_id"], "delegation": scope}
        for action, resource in [("agent.execute", agent)] + [
            (read_action(key), key) for key in scope.allowed_sources
        ]:
            if self.policy.evaluate(p, action, resource, task["purpose"], ctx).decision != "ALLOW":
                raise PolicyDeniedError("The delegated evidence boundary has changed")
        return scope

    def execute_task_pipeline(self, task_id, principal=None):
        task = self.repo.get("tasks", task_id)
        if not task or task["status"] != "QUEUED":
            return
        req_token = request_context.set(task["request_id"])
        trace_token = trace_context.set(task["trace_id"])
        try:
            try:
                task = self._save(task, "PLANNING", worker_id=uuid4().hex)
            except ConflictError:
                return
            self._run(task)
        except Exception as exc:
            current = self.repo.get("tasks", task_id)
            if (
                not current
                or current["status"] not in RUNNING
                or current.get("worker_id") != task.get("worker_id")
            ):
                return
            if isinstance(exc, LARAError):
                message, code = exc.message, exc.code
            else:
                logger.error("Pipeline failed (%s)", type(exc).__name__, extra={"task_id": task_id})
                message, code = "The runtime could not finish this investigation.", "PIPELINE_ERROR"
            status = "BLOCKED_POLICY" if isinstance(exc, PolicyDeniedError) else "FAILED"
            if code == "TASK_EXPIRED":
                status = "EXPIRED"
            failure = event(
                self.audit,
                current,
                "TASK_FAILED",
                reason_code=code,
                details={"agent_id": current.get("active_agent"), "status": status},
            )
            try:
                self._save(
                    current, status, events=[failure], error={"code": code, "message": message}
                )
            except ConflictError:
                pass
        finally:
            request_context.reset(req_token)
            trace_context.reset(trace_token)

    def _run(self, task):
        p = self._validate(task)
        plan = WorkPlan.model_validate(task["plan"])
        versions = {agent: self.registry.version(p.tenant_id, agent) for agent in AGENTS}
        for agent, version in versions.items():
            plan = plan_for_version(plan, agent, version["controls"])
        version_ids = {k: v["version_id"] for k, v in versions.items()}
        task = self._save(
            task,
            "ROUTING",
            agent_versions=version_ids,
            plan=plan.model_dump(),
            events=[
                event(
                    self.audit,
                    task,
                    "TASK_PLANNED",
                    details={
                        "plan_version": plan.version,
                        "capabilities": plan.required_capabilities,
                        "agent_versions": version_ids,
                    },
                )
            ],
        )
        route = self.highways.resolve_routes(p, task["task_id"], plan=plan, versions=versions)
        allowed = route["status"] == "RESOLVED"
        route_event = event(
            self.audit,
            task,
            "HIGHWAY_ROUTE_RESOLVED",
            policy_decision="ALLOW" if allowed else "DENY",
            action="graph.resolve",
            details={
                "route_id": route["route_id"],
                "graph_version": route["graph_version"],
                "selected_path": route["selected_path"],
                "decision_ids": route["policy_decision_ids"],
                "score": route["score"],
                "excluded": [item["reason_code"] for item in route["excluded_candidates"]],
            },
        )
        classification = max(
            [n["classification"] for n in route["nodes"] if n["selected"]] or ["INTERNAL"],
            key=lambda name: LEVELS[name],
        )
        if not allowed:
            self._save(
                task,
                "BLOCKED_POLICY",
                route=route,
                classification=classification,
                events=[route_event],
                error={
                    "code": "ROUTE_DENIED",
                    "message": "Physical control is unsupported."
                    if plan.blocked_action
                    else "An authorised path is missing for "
                    + ", ".join(route["missing_capabilities"])
                    + ".",
                },
            )
            return
        task = self._save(
            task, "RETRIEVING", route=route, classification=classification, events=[route_event]
        )
        p = self._validate(task)
        intake = self._scope(task, p, AGENTS[0], versions[AGENTS[0]])
        bundle = self.highways.retrieve_evidence(
            task["prompt"],
            p,
            task_id=task["task_id"],
            plan=plan,
            route=route,
            purpose=task["purpose"],
            attachment_ids=task["attachment_ids"],
            trace_id=task["trace_id"],
            scope=intake,
        )
        result = {
            "retrieved_evidence": [item.model_dump() for item in bundle.evidence],
            "observations": bundle.observations,
            "procedure": bundle.procedure,
            "issues": bundle.issues,
            "inspection_id": bundle.inspection_id,
            "action_status": "NO_ACTION",
            "is_simulated": True,
            "provider": settings.LARA_MODEL_PROVIDER,
            "model": settings.LARA_MODEL,
            "delegations": [],
        }
        if bundle.issues:
            self._save(
                task,
                "NEEDS_INPUT",
                result=result,
                asset_id=bundle.asset_id,
                events=[
                    event(
                        self.audit,
                        task,
                        "EVIDENCE_INCOMPLETE",
                        details={"count": len(bundle.issues)},
                    )
                ],
            )
            return
        task = self._save(
            task,
            "DELEGATING",
            result=result,
            asset_id=bundle.asset_id,
            incident_id=bundle.incident_id,
            inspection_id=bundle.inspection_id,
        )
        specialists = Specialists(self.model or get_model_adapter(), bundle, task["prompt"])
        sources = {item.source_id for item in specialists.items.values()}
        safe_ids = [item.evidence_id for item in specialists.items.values()]
        parent = intake.delegation_id
        rules = settings.LARA_MODEL_PROVIDER == "rules" and self.model is None
        for index, agent in enumerate(AGENTS):
            p = self._validate(task)
            scope = self._scope(
                task,
                p,
                agent,
                versions[agent],
                parent=parent,
                sources=sources,
                tools=["tool:calculator-safe"] if index == 1 else [],
            )
            parent = scope.delegation_id
            grant = {
                **scope.model_dump(mode="json"),
                "objective": plan.subtasks[index].purpose,
                "output_schema": agent.split(":")[1],
                "evidence_ids": safe_ids,
                "content_hash": versions[agent]["content_hash"],
                "prompt_protocol": PROMPT_PROTOCOL,
            }
            result = {**result, "delegations": [*result["delegations"], grant]}
            task = self._save(
                task,
                "VERIFYING" if index == 2 else None,
                result=result,
                active_agent=agent,
                events=[
                    event(
                        self.audit,
                        task,
                        "AGENT_DELEGATED",
                        action="agent.execute",
                        resource_id=agent,
                        policy_decision="ALLOW",
                        details=grant,
                    )
                ],
            )
            if index == 1:
                comparisons = []
                for row in bundle.observations:
                    expr = f"{row['value']} - {row['threshold']}"
                    delta = self.tools.execute_calculator(
                        p, task["task_id"], expr, task=task, scope=scope
                    )["result"]
                    comparisons.append({**row, "delta": round(delta, 6)})
                result = {**result, "observations": comparisons}
            metadata = {
                "agent_id": agent,
                "version": scope.agent_version,
                "provider": settings.LARA_MODEL_PROVIDER,
                "prompt_protocol": PROMPT_PROTOCOL,
                "model": settings.LARA_MODEL,
                "evidence_count": len(safe_ids),
            }
            if not rules:
                self.audit.record_event(
                    "MODEL_REQUESTED",
                    p.principal_id,
                    tenant_id=p.tenant_id,
                    task_id=task["task_id"],
                    trace_id=task["trace_id"],
                    details=metadata,
                )
            start = monotonic()

            output, tokens = asyncio.run(
                _invoke_specialist(specialists, task, agent, versions[agent], rules)
            )
            self._validate(task)
            metadata.update(duration_ms=round((monotonic() - start) * 1000), usage=tokens)
            result = {**result, agent.split(":")[1]: output}
            task = self._save(
                task,
                result=result,
                active_agent=None,
                events=[
                    event(
                        self.audit,
                        task,
                        "RULES_APPLIED" if rules else "MODEL_COMPLETED",
                        details=metadata,
                    ),
                    event(
                        self.audit,
                        task,
                        "AGENT_COMPLETED",
                        resource_id=agent,
                        details={
                            "agent_id": agent,
                            "version": scope.agent_version,
                            "output_hash": fingerprint(output),
                        },
                    ),
                ],
            )
        self._finish(task, self._validate(task), result)

    def _finish(self, task, p, result):
        verification = result["verification"]
        passed = verification["verification_status"] == "PASSED"
        decision = event(
            self.audit,
            task,
            "VERIFICATION_COMPLETED",
            action="output.verify",
            details={
                "status": verification["verification_status"],
                "checks": verification["checks"],
            },
        )
        writes, checks = {}, {}
        if not passed:
            signal_id = "sig_" + task["task_id"]
            writes["signals", signal_id] = {
                "failure_id": signal_id,
                "agent_id": "agent:analysis",
                "tenant_id": p.tenant_id,
                "trace_id": task["trace_id"],
                "task_id": task["task_id"],
                "failure_type": "VERIFICATION_REVIEW",
                "observed_output": "The verifier flagged citation coverage, revision or unsupported claims.",
                "created_at": now_iso(),
                "synthetic": task["synthetic"],
            }
            self._save(task, "NEEDS_REVIEW", result=result, events=[decision], writes=writes)
            return
        draft = {
            "title": task["title"],
            "asset_id": task["asset_id"],
            "incident_id": task["incident_id"],
            "inspection_id": result["inspection_id"],
            "recommendation": result["analysis"]["recommendation"],
            "uncertainty": result["analysis"]["uncertainty"],
            "procedure": result["procedure"],
            "observations": result["observations"],
            "evidence_ids": [e["evidence_id"] for e in result["retrieved_evidence"]],
            "verification_status": verification["verification_status"],
            "trace_id": task["trace_id"],
            "prepared_at": now_iso(),
            "action": "SIMULATED" if task["request_maintenance"] else "INVESTIGATION_ONLY",
        }
        result = {**result, "work_package": draft}
        events = [
            decision,
            event(
                self.audit,
                task,
                "WORK_PACKAGE_PREPARED",
                details={"package_hash": fingerprint(draft), "mode": draft["action"]},
            ),
        ]
        status, approvals = "COMPLETED", []
        if task["request_maintenance"]:
            approval = self.tools.request_maintenance(task, p, draft)
            approval_id = approval["approval_id"]
            key = ("approvals", approval_id)
            writes[key], checks[key] = approval, None
            status, approvals = "AWAITING_APPROVAL", [approval_id]
            result.update(action_status="AWAITING_SUPERVISOR_APPROVAL", approval_id=approval_id)
            events.append(
                event(
                    self.audit,
                    task,
                    "APPROVAL_REQUESTED",
                    action=approval["action"],
                    resource_id=approval_id,
                    reason_code=approval["reason_code"],
                    policy_decision="REQUIRE_APPROVAL",
                    details={"approval_id": approval_id, "decision_id": approval["decision_id"]},
                )
            )
        self._save(
            task,
            status,
            result=result,
            approvals=approvals,
            events=events,
            writes=writes,
            checks=checks,
        )

    def expire_if_needed(self, task):
        if task["status"] in RUNNING and task.get("deadline") and expired(task["deadline"]):
            try:
                return self._save(
                    task,
                    "EXPIRED",
                    error={"code": "TASK_EXPIRED", "message": "The execution deadline passed."},
                )
            except ConflictError:
                return self.repo.get("tasks", task["task_id"])
        if (
            task["status"] in RUNNING - {"QUEUED"}
            and task.get("lease_expires_at")
            and expired(task["lease_expires_at"])
        ):
            try:
                return self._save(
                    task,
                    "FAILED",
                    actor="system:recovery",
                    error={
                        "code": "EXECUTION_INTERRUPTED",
                        "message": "The worker stopped before recording the result. Start a new attempt to continue.",
                    },
                    events=[
                        event(
                            self.audit,
                            task,
                            "EXECUTION_INTERRUPTED",
                            actor="system:recovery",
                            details={
                                "from_status": task["status"],
                                "agent_id": task.get("active_agent"),
                            },
                        )
                    ],
                )
            except ConflictError:
                return self.repo.get("tasks", task["task_id"])
        if task["status"] == "AWAITING_APPROVAL":
            from backend.app.services.approvals import ApprovalService

            return ApprovalService(self.repo).expire_if_needed(task)
        return task

    def cancel(self, task, p):
        if task["created_by"] != p.principal_id and "runtime_admin" not in p.roles:
            raise PolicyDeniedError("Only the owner or runtime administrator can cancel this task")
        writes, checks = {}, {}
        if task["status"] == "AWAITING_APPROVAL":
            key = ("approvals", task["result"]["approval_id"])
            approval = self.repo.get(*key)
            if (
                not approval
                or approval["status"] != "PENDING"
                or approval["tenant_id"] != p.tenant_id
            ):
                raise ConflictError("This approval has already changed")
            writes[key], checks[key] = {**approval, "status": "CANCELLED"}, approval
        result = {**(task.get("result") or {}), "action_status": "CANCELLED"}
        return self._save(
            task,
            "CANCELLED",
            actor=p.principal_id,
            writes=writes,
            checks=checks,
            result=result,
            events=[
                event(
                    self.audit, task, "TASK_CANCELLED", actor=p.principal_id, action="task.cancel"
                )
            ],
        )
