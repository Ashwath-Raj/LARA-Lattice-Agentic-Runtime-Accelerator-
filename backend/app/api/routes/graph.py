from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from backend.app.core.dependencies import get_current_principal
from backend.app.core.errors import PolicyDeniedError
from backend.app.domain.models import Principal
from backend.app.schemas.api import GraphSummaryResponse, RoutePreviewRequest
from backend.app.schemas.highways import (
    Edge,
    GraphCatalogue,
    GraphVersion,
    Node,
    RouteResolveResponse,
)
from backend.app.services.access import require_task, sources_visible
from backend.app.services.audit import AuditService
from backend.app.services.highways import HighwayResolver
from backend.app.services.planning import Purpose, make_plan

router = APIRouter(prefix="/graph", tags=["graph"])
highways = HighwayResolver()


class Preview(RoutePreviewRequest):
    purpose: Purpose | None = None
    request_maintenance: bool | None = None
    attachments: bool = False


class Availability(BaseModel):
    enabled: bool
    graph_version: int = Field(ge=1)
    reason: str = Field(min_length=8, max_length=300)


@router.get("/summary", response_model=GraphSummaryResponse)
def summary(
    principal: Principal = Depends(get_current_principal),
    purpose: Purpose = "incident_investigation",
):
    return highways.get_summary(principal, purpose)


@router.get("/nodes", response_model=list[Node])
def nodes(
    type: str | None = None,
    principal: Principal = Depends(get_current_principal),
    purpose: Purpose = "incident_investigation",
):
    return highways.get_nodes(principal, type, purpose)


@router.get("/edges", response_model=list[Edge])
def edges(
    principal: Principal = Depends(get_current_principal),
    purpose: Purpose = "incident_investigation",
):
    return highways.get_edges(principal, purpose)


@router.get("/routes/resolve", response_model=RouteResolveResponse)
def resolve(task_id: str, principal: Principal = Depends(get_current_principal)):
    task = require_task(highways.repo, principal, task_id)
    if not sources_visible(highways.repo, principal, task):
        raise PolicyDeniedError("The investigation is outside your operational scope")
    plan = make_plan(
        task["prompt"],
        incident_id=task.get("incident_id"),
        inspection_id=task.get("inspection_id"),
        asset_id=task.get("asset_id"),
        purpose=task.get("purpose"),
        attachments=bool(task.get("attachment_ids")),
        request_maintenance=task.get("request_maintenance"),
    )
    result = highways.resolve_routes(principal, task_id, plan=plan)
    # The task owner can read this trace, even if the viewer has wider authority.
    # Record the lookup without disclosing resource IDs, names or extra capabilities.
    AuditService(highways.repo).record_event(
        "HIGHWAY_ROUTE_RECHECKED",
        principal.principal_id,
        tenant_id=principal.tenant_id,
        task_id=task_id,
        trace_id=task["trace_id"],
        action="graph.recheck",
        details={
            "route_id": result["route_id"],
            "status": result["status"],
            "graph_version": result["graph_version"],
        },
    )
    return result


@router.post("/routes/preview", response_model=RouteResolveResponse)
def preview(req: Preview, principal: Principal = Depends(get_current_principal)):
    result = highways.preview_route(principal=principal, **req.model_dump())
    AuditService().record_event(
        "ROUTE_PREVIEWED",
        principal.principal_id,
        tenant_id=principal.tenant_id,
        action="graph.preview",
        details={
            "route_id": result["route_id"],
            "status": result["status"],
            "graph_version": result["graph_version"],
        },
    )
    return result


@router.get("/version", response_model=GraphVersion)
def version(principal: Principal = Depends(get_current_principal)):
    return highways.get_version(principal)


@router.get("/catalogue", response_model=GraphCatalogue)
def catalogue(principal: Principal = Depends(get_current_principal)):
    if "runtime_admin" not in principal.roles:
        raise PolicyDeniedError("Administrator role required")
    return highways.availability_catalogue(principal)


@router.post("/{kind}/{key}/availability", response_model=GraphVersion)
def set_availability(
    kind: Literal["nodes", "edges"],
    key: str,
    req: Availability,
    principal: Principal = Depends(get_current_principal),
):
    return highways.set_enabled(principal, kind, key, req.enabled, req.graph_version, req.reason)
