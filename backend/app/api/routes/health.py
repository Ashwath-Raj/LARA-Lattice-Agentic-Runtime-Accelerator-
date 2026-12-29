from fastapi import APIRouter, Depends, Response

from backend.app.adapters.models import model_status
from backend.app.core.config import settings
from backend.app.core.dependencies import get_current_principal
from backend.app.domain.models import Principal
from backend.app.repositories.base import get_repository, tenant_key
from backend.app.schemas.operations import Probe, Runtime
from backend.app.services.identity import active_member

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", response_model=Probe)
def liveness():
    return {"status": "alive"}


@router.get("/ready", response_model=Probe, responses={503: {"model": Probe}})
def readiness(response: Response):
    try:
        repo = get_repository()
        # Liveness and readiness do not invoke a model or leak profile details.
        workspaces = {m["tenant_id"]: m for m in repo.list("graph_meta") if m.get("tenant_id")}
        ready = any(
            active_member(account, workspaces.get(account.get("tenant_id")))
            for account in repo.list("principals")
        )
    except Exception:
        ready = False
    if not ready:
        response.status_code = 503
    return {"status": "ready" if ready else "not_ready"}


@router.get("/runtime", response_model=Runtime)
def runtime_status(principal: Principal = Depends(get_current_principal)):
    meta = get_repository().get("graph_meta", tenant_key(principal.tenant_id, "current"))
    model = model_status()
    ready = bool(meta and model["status"] not in {"unreachable", "model_missing"})
    return {
        "status": "ready" if ready else "degraded",
        "version": settings.VERSION,
        "repository": settings.LARA_REPOSITORY,
        "storage": settings.LARA_STORAGE,
        "model": model,
        "demo": bool((meta or {}).get("synthetic")),
        "graph_version": (meta or {}).get("version"),
        "sandbox": "disabled" if settings.GOBOXD_KILL_SWITCH else "configured",
        "maintenance": "simulated",
        "max_upload_bytes": settings.MAX_UPLOAD_SIZE_BYTES,
    }
