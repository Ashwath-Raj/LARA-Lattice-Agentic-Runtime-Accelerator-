"""Allowed state changes are enforced on persisted, compare-and-swap task snapshots."""

from datetime import datetime, timezone

from backend.app.core.errors import ConflictError
from backend.app.services.audit import now_iso

RUNNING = {"QUEUED", "PLANNING", "ROUTING", "RETRIEVING", "DELEGATING", "VERIFYING"}
TERMINAL = {
    "CANCELLED",
    "FAILED",
    "BLOCKED_POLICY",
    "COMPLETED",
    "NEEDS_INPUT",
    "NEEDS_REVIEW",
    "EXPIRED",
}
ALLOWED = {
    "QUEUED": {"PLANNING"},
    "PLANNING": {"ROUTING"},
    "ROUTING": {"RETRIEVING"},
    "RETRIEVING": {"DELEGATING"},
    "DELEGATING": {"VERIFYING"},
    "VERIFYING": {"AWAITING_APPROVAL", "COMPLETED"},
    "AWAITING_APPROVAL": {"CANCELLED", "EXPIRED", "EXECUTING"},
    "EXECUTING": {"COMPLETED"},
}


def event(audit, task, kind, *, actor=None, **values):
    return audit.event(
        kind,
        actor or task["created_by"],
        task_id=task["task_id"],
        trace_id=task["trace_id"],
        tenant_id=task["tenant_id"],
        **values,
    )


def transition(audit, task, status, *, actor=None, **changes):
    before = task["status"]
    allowed = ALLOWED.get(before, set())
    if before in RUNNING:
        allowed = allowed | (TERMINAL - {"COMPLETED"})
    if status not in allowed:
        raise ConflictError(f"Cannot move a task from {before} to {status}")
    next_task = {**task, **changes, "status": status, "updated_at": now_iso()}
    if status not in RUNNING:
        next_task["active_agent"] = None
        next_task["finished_at"] = next_task["updated_at"]
    change = event(
        audit,
        task,
        "TASK_STATE_TRANSITION",
        actor=actor,
        details={
            "from_status": before,
            "to_status": status,
            "attempt": task["attempt"],
        },
    )
    return next_task, change


def expired(timestamp):
    return datetime.fromisoformat(timestamp) <= datetime.now(timezone.utc)
