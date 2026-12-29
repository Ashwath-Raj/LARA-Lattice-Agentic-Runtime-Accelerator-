from fastapi import APIRouter, Depends

from backend.app.core.dependencies import get_current_principal
from backend.app.core.errors import PolicyDeniedError
from backend.app.domain.models import AuditEvent, Principal
from backend.app.repositories.base import get_repository
from backend.app.schemas.api import PrincipalResponse
from backend.app.services.access import visible_events
from backend.app.services.audit import AuditService
from backend.app.services.policy import ROLE_PERMISSIONS

router = APIRouter(prefix="/governance", tags=["governance"])
repo = get_repository()
audit = AuditService(repo)


class DirectoryEntry(PrincipalResponse):
    disabled: bool = False


@router.get("/principals", response_model=list[DirectoryEntry])
def list_principals(principal: Principal = Depends(get_current_principal)):
    if "runtime_admin" not in principal.roles:
        raise PolicyDeniedError("Only administrators can view workspace accounts")
    return repo.list("principals", {"tenant_id": principal.tenant_id})


@router.get("/permissions", response_model=dict[str, list[str]])
def permissions(principal: Principal = Depends(get_current_principal)):
    return {r: sorted(ROLE_PERMISSIONS[r]) for r in principal.roles}


@router.get("/decisions", response_model=list[AuditEvent])
def list_decisions(
    task_id: str | None = None, principal: Principal = Depends(get_current_principal)
):
    rows = audit.list_events(task_id=task_id, tenant_id=principal.tenant_id)
    return visible_events(repo, principal, [r for r in rows if r.get("policy_decision")])[:200]
