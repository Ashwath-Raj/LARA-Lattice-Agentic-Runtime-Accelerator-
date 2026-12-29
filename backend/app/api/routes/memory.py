"""Supervisors may release a bounded, evidence-derived record from approved work."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from backend.app.core.dependencies import get_current_principal
from backend.app.core.errors import ConflictError, NotFoundError, PolicyDeniedError
from backend.app.domain.models import Principal
from backend.app.repositories.base import get_repository
from backend.app.schemas.work import ApprovedMemory
from backend.app.services.access import project_task, require_task
from backend.app.services.audit import AuditService, now_iso
from backend.app.services.policy import PolicyEngine, matches_work
from backend.app.services.workflow import event, expired

router = APIRouter(prefix="/memory", tags=["memory"])
repo = get_repository()
audit = AuditService(repo)


class Release(BaseModel):
    retention_days: int = Field(default=30, ge=1, le=365)
    reason: str = Field(min_length=8, max_length=400)


class Revocation(BaseModel):
    reason: str = Field(min_length=8, max_length=400)


def can_read(p):
    return (
        PolicyEngine(repo)
        .evaluate(p, "memory.read", "memory:reviewed-cases", "incident_investigation")
        .decision
        == "ALLOW"
    )


@router.get("", response_model=list[ApprovedMemory])
def approved_memories(
    principal: Principal = Depends(get_current_principal), asset_id: str | None = None
):
    if not can_read(principal):
        raise PolicyDeniedError("Memory unavailable for this role")
    rows = repo.list("memory", {"tenant_id": principal.tenant_id, "status": "APPROVED"})
    return [
        row
        for row in rows
        if matches_work(principal, row)
        and row["classification"] == "INTERNAL"
        and not expired(row["expires_at"])
        and (not asset_id or row["asset_id"] == asset_id)
    ]


@router.post("/from-task/{task_id}", status_code=201, response_model=ApprovedMemory)
def release(task_id: str, req: Release, principal: Principal = Depends(get_current_principal)):
    task = require_task(repo, principal, task_id)
    if (
        "supervisor" not in principal.roles
        or not can_read(principal)
        or not matches_work(principal, task)
        or task.get("classification") != "INTERNAL"
        or project_task(repo, principal, task).get("redacted")
    ):
        raise PolicyDeniedError(
            "A supervisor may publish internal evidence from their own work scope"
        )
    result = task.get("result") or {}
    receipt = result.get("simulated_maintenance_execution")
    if (
        task["status"] != "COMPLETED"
        or not receipt
        or receipt["approved_by"] != principal.principal_id
    ):
        raise ConflictError("Only the reviewing supervisor can release an approved case")
    now = datetime.now(UTC)
    package = result["work_package"]
    procedure = package["procedure"]
    # No user prompt, attachment text, model-generated hypotheses or privileged reviewer notes.
    summary = (
        f"{package['asset_id']} · {len(package['observations'])} readings reviewed under "
        f"{procedure['document_id']} rev {procedure['revision']}. "
        f"{sum(r['above_threshold'] for r in package['observations'])} above the recorded review threshold. "
        "A simulated inspection request was approved."
    )
    memory_id = "mem_" + uuid4().hex[:16]
    record = {
        "memory_id": memory_id,
        "task_id": task_id,
        "trace_id": task["trace_id"],
        "owner": principal.principal_id,
        "tenant_id": principal.tenant_id,
        "classification": "INTERNAL",
        "project": task["project"],
        "department": task["department"],
        "status": "APPROVED",
        "asset_id": package["asset_id"],
        "created_at": now.isoformat(),
        "summary": summary,
        "evidence_ids": package["evidence_ids"],
        "approval_id": receipt["approval_id"],
        "expires_at": (now + timedelta(days=req.retention_days)).isoformat(),
    }
    key = ("tasks", task_id)
    if task.get("memory_id"):
        raise ConflictError("This case already has a memory record")
    audit.commit(
        {("memory", memory_id): record, key: {**task, "memory_id": memory_id}},
        {key: task, ("memory", memory_id): None},
        event(
            audit,
            task,
            "MEMORY_RELEASED",
            actor=principal.principal_id,
            resource_id=memory_id,
            action="memory.publish",
            policy_decision="ALLOW",
            details={"reason": req.reason, "expires_at": record["expires_at"]},
        ),
    )
    return record


@router.post("/{memory_id}/revoke", response_model=dict[str, str])
def revoke(memory_id: str, req: Revocation, principal: Principal = Depends(get_current_principal)):
    key = ("memory", memory_id)
    record = repo.get(*key)
    if not record or not matches_work(principal, record):
        raise NotFoundError("Memory record unavailable")
    if "supervisor" not in principal.roles:
        raise PolicyDeniedError("Supervisor access required")
    if record["status"] != "APPROVED":
        raise ConflictError("Memory has already been withdrawn")
    updated = {**record, "summary": "", "status": "REVOKED", "revoked_at": now_iso()}
    audit.commit(
        {key: updated},
        {key: record},
        audit.event(
            "MEMORY_REVOKED",
            principal.principal_id,
            tenant_id=principal.tenant_id,
            action="memory.revoke",
            trace_id=record["trace_id"],
            task_id=record["task_id"],
            resource_id=memory_id,
            details={"reason": req.reason},
        ),
    )
    return {"memory_id": memory_id, "status": "REVOKED"}
