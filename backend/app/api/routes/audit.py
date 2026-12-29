from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query

from backend.app.core.dependencies import get_current_principal
from backend.app.core.errors import NotFoundError
from backend.app.domain.models import AuditEvent, Principal
from backend.app.repositories.base import get_repository
from backend.app.services.access import visible_events
from backend.app.services.audit import AuditService
from backend.app.services.measures import PilotMeasures, report
from backend.app.services.planning import Purpose

router = APIRouter(prefix="/audit", tags=["audit"])
repo = get_repository()
audit_service = AuditService(repo)


@router.get("", response_model=list[AuditEvent])
def query_events(
    task_id: str | None = None,
    principal_id: str | None = None,
    event_type: str | None = None,
    trace_id: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(500, ge=1, le=2000),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(get_current_principal),
):
    events = audit_service.list_events(
        task_id=task_id, trace_id=trace_id, principal_id=principal_id, tenant_id=principal.tenant_id
    )
    if event_type:
        events = [e for e in events if e["event_type"] == event_type]
    if since or until:

        def utc(value):
            return value if value.tzinfo else value.replace(tzinfo=UTC)

        events = [
            e
            for e in events
            if (not since or datetime.fromisoformat(e["timestamp"]) >= utc(since))
            and (not until or datetime.fromisoformat(e["timestamp"]) <= utc(until))
        ]
    return visible_events(repo, principal, events)[offset : offset + limit]


@router.get("/events/{event_id}", response_model=AuditEvent)
def get_event(event_id: str, principal: Principal = Depends(get_current_principal)):
    event = repo.get("audit_events", event_id)
    result = visible_events(repo, principal, [event] if event else [])
    if not result:
        raise NotFoundError("Event unavailable")
    return result[0]


@router.get("/measures", response_model=PilotMeasures)
def pilot_measures(
    principal: Principal = Depends(get_current_principal),
    days: int = Query(30, ge=1, le=365),
    task_id: str | None = Query(None, max_length=80),
    purpose: Purpose | None = None,
    limit: int = Query(25, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """Time from submission to each milestone for visible attempts or one investigation."""
    return report(
        repo, principal, days=days, task_id=task_id, purpose=purpose, limit=limit, offset=offset
    )


@router.get("/{trace_id}", response_model=list[AuditEvent])
def by_trace(trace_id: str, principal: Principal = Depends(get_current_principal)):
    return visible_events(
        repo, principal, audit_service.list_events(trace_id=trace_id, tenant_id=principal.tenant_id)
    )
