from typing import Optional
from fastapi import Request
from backend.app.domain.models import Principal
from backend.app.core.config import settings
from backend.app.core.errors import AuthenticationError
from backend.app.services.identity import IdentityService

identity_service = IdentityService()


def get_current_principal(request: Request) -> Principal:
    """Dependency that extracts and validates the session cookie, resolving the server-side Principal."""
    session_id = request.cookies.get(settings.SESSION_COOKIE_NAME)
    # Also support Authorization: Bearer <session_id> for API testing
    if not session_id and "Authorization" in request.headers:
        auth_header = request.headers["Authorization"]
        if auth_header.startswith("Bearer "):
            session_id = auth_header[7:].strip()

    if not session_id:
        raise AuthenticationError("Authentication session cookie or Bearer token is required")

    principal = identity_service.validate_session(session_id)
    # The header can only narrow a valid session. A stale tab must never act under
    # another identity after a supervisor switches profiles in the same browser.
    expected = request.headers.get("X-Lara-Principal")
    if expected and expected != principal.principal_id:
        raise AuthenticationError("The active identity changed. Sign in again.")
    principal._session_id = session_id
    return principal


def get_optional_principal(request: Request) -> Optional[Principal]:
    try:
        return get_current_principal(request)
    except AuthenticationError:
        return None
