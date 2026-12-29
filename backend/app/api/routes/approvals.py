from fastapi import APIRouter, Depends

from backend.app.core.dependencies import get_current_principal
from backend.app.domain.models import Principal
from backend.app.schemas.api import ApprovalDecisionRequest, ApprovalResponse
from backend.app.services.approvals import ApprovalService

router = APIRouter(prefix="/approvals", tags=["approvals"])
service = ApprovalService()


@router.get("", response_model=list[ApprovalResponse], response_model_exclude_none=True)
def list_approvals(principal: Principal = Depends(get_current_principal)):
    return service.list(principal)


@router.get("/{approval_id}", response_model=ApprovalResponse, response_model_exclude_none=True)
def get_approval(approval_id: str, principal: Principal = Depends(get_current_principal)):
    return service.view(principal, approval_id)


@router.post(
    "/{approval_id}/decision", response_model=ApprovalResponse, response_model_exclude_none=True
)
def decide_approval(
    approval_id: str,
    req: ApprovalDecisionRequest,
    principal: Principal = Depends(get_current_principal),
):
    return service.decide(principal, approval_id, req.decision.value, req.reason)
