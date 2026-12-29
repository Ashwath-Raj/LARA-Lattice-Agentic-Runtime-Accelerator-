"""Authentication shared by private routes and the generated OpenAPI contract."""

from typing import Annotated

from fastapi import Header, Security
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer

from backend.app.core.config import settings
from backend.app.core.errors import AuthenticationError
from backend.app.domain.models import Principal
from backend.app.services.identity import IdentityService

identity_service = IdentityService()

cookie = APIKeyCookie(
    name=settings.SESSION_COOKIE_NAME,
    scheme_name="SessionCookie",
    auto_error=False,
    description="HttpOnly session issued by a successful sign-in.",
)
bearer = HTTPBearer(
    scheme_name="SessionBearer",
    auto_error=False,
    description="An existing LARA session for non-browser integrations.",
)


def get_current_principal(
    cookie_value: Annotated[str | None, Security(cookie)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
    expected: Annotated[
        str | None,
        Header(
            alias="X-Lara-Principal",
            max_length=80,
            description="Optional stale-tab check. This value cannot grant a role or switch identity.",
        ),
    ] = None,
) -> Principal:
    token = cookie_value or (credentials.credentials if credentials else None)
    if not token:
        raise AuthenticationError("Authentication session cookie or Bearer token is required")
    principal = identity_service.validate_session(token)
    if expected and expected != principal.principal_id:
        raise AuthenticationError("The active identity changed. Sign in again.")
    return principal
