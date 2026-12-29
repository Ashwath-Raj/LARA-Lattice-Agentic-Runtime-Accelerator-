from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Depends, Request, Response

from backend.app.core.config import settings
from backend.app.core.dependencies import get_current_principal
from backend.app.core.errors import AuthenticationError, LARAError
from backend.app.domain.models import Principal
from backend.app.schemas.api import DemoLoginRequest, DemoLoginResponse, PrincipalResponse
from backend.app.schemas.operations import LoginOptions
from backend.app.services.identity import IdentityService

router = APIRouter(prefix="/auth", tags=["auth"])
identity_svc = IdentityService()
_attempts = defaultdict(deque)
_lock = Lock()


def _limit(request):
    ip = request.client.host if request.client else "unknown"
    with _lock:
        now = monotonic()
        if len(_attempts) > 4096:
            for key in [key for key, times in _attempts.items() if times[-1] < now - 60]:
                del _attempts[key]
        recent = _attempts[ip]
        while recent and recent[0] < now - 60:
            recent.popleft()
        if len(recent) >= 30:
            raise LARAError(
                "Too many sign-in attempts. Try again in one minute.", "RATE_LIMIT", 429
            )
        recent.append(now)


@router.get("/options", response_model=LoginOptions)
def options():
    choices = []
    if settings.LARA_DEMO:
        for row in identity_svc.repo.list(
            "principals", {"tenant_id": "demo-enterprise", "synthetic": True}
        ):
            principal = identity_svc.get_principal(row["principal_id"])
            if principal:
                choices.append(PrincipalResponse.model_validate(principal.model_dump()))
    return {"demo": bool(settings.LARA_DEMO), "identities": choices}


@router.post("/demo-login", response_model=DemoLoginResponse)
@router.post("/login", response_model=DemoLoginResponse)
def login(req: DemoLoginRequest, request: Request, response: Response):
    _limit(request)
    demo = request.url.path.endswith("/demo-login")
    if demo and not settings.LARA_DEMO:
        raise AuthenticationError("Demo sign-in is disabled")
    session = identity_svc.authenticate_demo_principal(req.principal_id, req.password, demo=demo)
    previous = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if previous:
        identity_svc.invalidate_session(previous)
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=session.session_id,
        max_age=settings.SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
    )
    p = PrincipalResponse.model_validate(identity_svc.get_principal(req.principal_id).model_dump())
    return DemoLoginResponse(
        principal=p,
        session_expires_at=session.expires_at,
        principal_id=p.principal_id,
        display_name=p.display_name,
        roles=p.roles,
        attributes=p.attributes,
    )


@router.get("/me", response_model=PrincipalResponse)
def get_me(principal: Principal = Depends(get_current_principal)):
    return principal.model_dump()


@router.post("/logout", status_code=204)
def logout(response: Response, principal: Principal = Depends(get_current_principal)):
    identity_svc.invalidate_session(principal._session_id)
    response.delete_cookie(
        settings.SESSION_COOKIE_NAME,
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
    )
