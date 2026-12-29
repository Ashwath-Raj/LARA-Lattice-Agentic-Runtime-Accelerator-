from fastapi import APIRouter, Depends

from backend.app.core.dependencies import get_current_principal
from backend.app.core.errors import PolicyDeniedError
from backend.app.domain.models import Principal
from backend.app.schemas.api import PolicyDecisionResponse, PolicyRequest
from backend.app.services.audit import AuditService
from backend.app.services.identity import IdentityService
from backend.app.services.policy import PolicyEngine

router = APIRouter(prefix="/policies", tags=["policies"])
policy_engine = PolicyEngine()


@router.post("/evaluate", response_model=PolicyDecisionResponse)
def evaluate_policy(req: PolicyRequest, principal: Principal = Depends(get_current_principal)):
    subject = principal
    if req.principal_id and req.principal_id != principal.principal_id:
        if "runtime_admin" not in principal.roles:
            raise PolicyDeniedError("Only administrators can simulate another identity")
        subject = IdentityService().get_principal(req.principal_id)
        if not subject or subject.tenant_id != principal.tenant_id:
            raise PolicyDeniedError("Identity outside workspace")
    decision = policy_engine.evaluate(subject, req.action, req.resource_id, req.purpose)
    AuditService().record_event(
        "POLICY_SIMULATED",
        principal.principal_id,
        tenant_id=principal.tenant_id,
        action=req.action,
        resource_id=req.resource_id if decision.decision != "DENY" else None,
        policy_decision=decision.decision,
        reason_code=decision.reason_code,
        details={
            "subject": subject.principal_id,
            "purpose": req.purpose,
            "decision_id": decision.decision_id,
            "policy_id": decision.policy_id,
        },
    )
    return decision.model_dump()
