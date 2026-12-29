from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.app.core.dependencies import get_current_principal
from backend.app.core.errors import ConflictError, PolicyDeniedError
from backend.app.domain.models import AuditEvent, Principal
from backend.app.schemas.api import TaskAccepted, TaskCreate, TaskResponse
from backend.app.schemas.operations import CaseBundle
from backend.app.schemas.work import ReportOption
from backend.app.services.access import project_task, require_task, visible, visible_events
from backend.app.services.audit import now_iso
from backend.app.services.measures import measure
from backend.app.services.orchestrator import OrchestratorService
from backend.app.services.planning import Purpose
from backend.app.services.policy import entitled
from backend.app.services.retrieval import DeterministicKnowledgeRetrievalEngine
from backend.app.services.workflow import TERMINAL, event

router = APIRouter(prefix="/tasks", tags=["tasks"])
orchestrator = OrchestratorService()
repo, audit = orchestrator.repo, orchestrator.audit
Actor = Annotated[Principal, Depends(get_current_principal)]
RequestKey = Annotated[str | None, Header(alias="Idempotency-Key", min_length=8, max_length=100)]


@router.get("", response_model=list[TaskResponse])
def list_tasks(principal: Actor):
    tasks = repo.list("tasks", {"tenant_id": principal.tenant_id})
    permissions = {}
    return [
        project_task(
            repo, principal, orchestrator.expire_if_needed(t), summary=True, permissions=permissions
        )
        for t in sorted(tasks, key=lambda t: t["created_at"], reverse=True)
        if visible(principal, t)
    ]


@router.get("/catalogue", response_model=dict[str, list[ReportOption]])
def catalogue(
    principal: Actor,
    purpose: Purpose | None = None,
    q: str = Query("", max_length=150, description="Match a report ID, asset ID or site"),
    pin: str | None = Query(None, max_length=64, description="Prefer an accessible report ID"),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
):
    """Find report summaries within the caller's current work scope."""
    return DeterministicKnowledgeRetrievalEngine(repo).catalogue(
        principal, purpose=purpose, q=q, pin=pin, offset=offset, limit=limit
    )


@router.post("", response_model=TaskAccepted, status_code=202)
def create_task(req: TaskCreate, principal: Actor, request_key: RequestKey = None):
    return orchestrator.create_task(principal, **req.model_dump(), idempotency_key=request_key)


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(task_id: str, principal: Actor):
    task = orchestrator.expire_if_needed(require_task(repo, principal, task_id))
    return project_task(repo, principal, task)


@router.get("/{task_id}/events", response_model=list[AuditEvent])
def get_task_events(task_id: str, principal: Actor):
    require_task(repo, principal, task_id)
    return visible_events(
        repo, principal, audit.list_events(task_id=task_id, tenant_id=principal.tenant_id)
    )


@router.post("/{task_id}/run", response_model=TaskAccepted, status_code=202)
def rerun(task_id: str, principal: Actor, request_key: RequestKey = None):
    task = orchestrator.expire_if_needed(require_task(repo, principal, task_id))
    if task["status"] not in TERMINAL or task["status"] == "BLOCKED_POLICY":
        raise ConflictError("Finish this investigation or submit a new authorised request")
    if task["created_by"] != principal.principal_id or project_task(repo, principal, task).get(
        "redacted"
    ):
        raise PolicyDeniedError(
            "A new attempt requires the initiating identity and current source access"
        )
    return orchestrator.create_task(
        principal,
        task["prompt"],
        title=task["title"],
        incident_id=task["incident_id"],
        inspection_id=task.get("inspection_id"),
        asset_id=task["asset_id"],
        purpose=task["purpose"],
        request_maintenance=task["request_maintenance"],
        attachment_ids=task["attachment_ids"],
        previous=task,
        idempotency_key=request_key,
    )


@router.post("/{task_id}/revise", response_model=TaskAccepted, status_code=202)
def revise(task_id: str, req: TaskCreate, principal: Actor, request_key: RequestKey = None):
    """Create a new, linked attempt. The earlier task and its trace remain intact."""
    prior = orchestrator.expire_if_needed(require_task(repo, principal, task_id))
    if prior["status"] not in {"NEEDS_INPUT", "NEEDS_REVIEW", "FAILED", "EXPIRED"}:
        raise ConflictError("Only unresolved investigations can be revised")
    if prior["created_by"] != principal.principal_id or project_task(repo, principal, prior).get(
        "redacted"
    ):
        raise PolicyDeniedError(
            "Only the initiating identity with current access can revise this request"
        )
    if req.purpose != prior["purpose"]:
        raise ConflictError("Open a separate investigation to switch workflows")
    return orchestrator.create_task(
        principal, **req.model_dump(), previous=prior, idempotency_key=request_key
    )


@router.post("/{task_id}/cancel", response_model=TaskResponse)
def cancel_task(task_id: str, principal: Actor):
    task = orchestrator.cancel(require_task(repo, principal, task_id), principal)
    return project_task(repo, principal, task)


@router.get("/{task_id}/bundle", response_model=CaseBundle)
def export_bundle(task_id: str, principal: Actor):
    task = get_task(task_id, principal)
    if task.get("redacted") or not task.get("result"):
        raise PolicyDeniedError("An authorised result is required to export evidence")
    audit.record_event(
        "BUNDLE_EXPORTED",
        principal.principal_id,
        tenant_id=principal.tenant_id,
        trace_id=task["trace_id"],
        task_id=task_id,
        action="task.export",
        policy_decision="ALLOW",
    )
    events = list(reversed(get_task_events(task_id, principal)))
    return JSONResponse(
        {
            "format": "lara.work-package.v1",
            "exported_at": now_iso(),
            "notice": "Maintenance submission is simulated. No equipment control or production dispatch.",
            "task": TaskResponse.model_validate(task).model_dump(mode="json", exclude_unset=True),
            "events": events,
            "measures": measure(task, events).model_dump(mode="json"),
        },
        headers={"Content-Disposition": f'attachment; filename="lara-{task_id}.json"'},
    )


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["FEEDBACK", "CORRECTION"] = "FEEDBACK"
    target: Literal["agent:research", "agent:analysis", "agent:verification"]
    message: str = Field(min_length=10, max_length=800)


@router.post("/{task_id}/feedback", status_code=201, response_model=dict[str, str])
def feedback(task_id: str, payload: Feedback, principal: Actor):
    task = get_task(task_id, principal)
    if task.get("redacted") or not entitled(principal, "feedback.submit"):
        raise PolicyDeniedError("Feedback requires access to the underlying work")
    if task["status"] not in TERMINAL | {"AWAITING_APPROVAL"}:
        raise ConflictError("Wait for an investigation result before submitting feedback")
    signal = {
        "failure_id": f"sig_{uuid4().hex[:16]}",
        "task_id": task_id,
        "tenant_id": principal.tenant_id,
        "trace_id": task["trace_id"],
        "agent_id": payload.target,
        "created_at": now_iso(),
        "observed_output": payload.message.strip(),
        "failure_type": "REVIEWER_FEEDBACK",
        "kind": payload.kind,
        "synthetic": task["synthetic"],
        "reported_by": principal.principal_id,
    }
    audit.commit(
        {("signals", signal["failure_id"]): signal},
        {},
        event(
            audit,
            task,
            "REVIEWER_FEEDBACK",
            actor=principal.principal_id,
            resource_id=signal["failure_id"],
            action="feedback.submit",
            details={"agent_id": payload.target, "kind": payload.kind},
        ),
    )
    return {"signal_id": signal["failure_id"]}
