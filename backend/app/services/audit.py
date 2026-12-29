"""Application events. A change can be committed together with its supporting trace."""

from contextvars import ContextVar
from datetime import datetime, timezone
import uuid

from backend.app.domain.models import AuditEvent
from backend.app.repositories.base import get_repository

request_context: ContextVar[str | None] = ContextVar("request_id", default=None)
trace_context: ContextVar[str | None] = ContextVar("trace_id", default=None)


def now_iso():
    return datetime.now(timezone.utc).isoformat()


class AuditService:
    def __init__(self, repo=None):
        self.repo = repo or get_repository()

    def event(
        self,
        event_type,
        principal_id=None,
        task_id=None,
        trace_id=None,
        action=None,
        resource_id=None,
        policy_decision=None,
        reason_code=None,
        details=None,
        tenant_id=None,
        request_id=None,
    ) -> AuditEvent:
        if not tenant_id:
            actor = self.repo.get("principals", principal_id) if principal_id else None
            tenant_id = (actor or {}).get("tenant_id")
        if not tenant_id:
            raise ValueError("An audit event requires an explicit tenant")
        return AuditEvent(
            event_id=f"evt_{uuid.uuid4().hex}",
            timestamp=now_iso(),
            request_id=request_id or request_context.get() or f"req_{uuid.uuid4().hex[:16]}",
            trace_id=trace_id or trace_context.get() or f"trc_{uuid.uuid4().hex[:16]}",
            task_id=task_id,
            principal_id=principal_id,
            tenant_id=tenant_id,
            event_type=event_type,
            action=action,
            resource_id=resource_id,
            policy_decision=policy_decision,
            reason_code=reason_code,
            details=details or {},
        )

    def commit(self, changes, expected, *events):
        writes = dict(changes)
        for event in events:
            writes["audit_events", event.event_id] = event.model_dump(mode="json")
        self.repo.commit(writes, expected)

    def record_event(self, *args, **kwargs) -> AuditEvent:
        event = self.event(*args, **kwargs)
        self.commit({}, {}, event)
        return event

    def list_events(
        self, principal_id=None, task_id=None, trace_id=None, tenant_id="demo-enterprise"
    ):
        filters = {"tenant_id": tenant_id}
        for key, value in (
            ("task_id", task_id),
            ("trace_id", trace_id),
            ("principal_id", principal_id),
        ):
            if value:
                filters[key] = value
        events = self.repo.list("audit_events", filters)
        return sorted(events, key=lambda x: x.get("timestamp", ""), reverse=True)
