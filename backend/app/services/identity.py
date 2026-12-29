"""Authenticated sessions resolve the current server-side principal on every request."""

from datetime import datetime, timedelta, timezone
import hmac
import secrets
import re

from backend.app.core.config import settings
from backend.app.core.errors import AuthenticationError, ConflictError
from backend.app.core.security import verify_password
from backend.app.domain.models import Principal, Session, RoleEnum
from backend.app.repositories.base import get_repository
from backend.app.services.audit import AuditService, now_iso


def session_key(token: str):
    return hmac.digest(settings.get_secret_key().encode(), token.encode(), "sha256").hex()


class IdentityService:
    def __init__(self, repo=None):
        self.repo = repo or get_repository()
        self.audit = AuditService(self.repo)

    def get_principal(self, principal_id: str) -> Principal | None:
        data = self.repo.get("principals", principal_id)
        if (
            not data
            or not data.get("tenant_id")
            or data.get("principal_id") != principal_id
            or data.get("disabled")
            or (data.get("synthetic") and not settings.LARA_DEMO)
            or data.get("attributes", {}).get("employment_status") != "active"
            or not data.get("roles")
            or not set(data["roles"]) <= {r.value for r in RoleEnum}
        ):
            return None
        return Principal.model_validate(data)

    def authenticate_demo_principal(
        self, principal_id: str, password: str | None = None, *, demo: bool | None = None
    ) -> Session:
        data = self.repo.get("principals", principal_id)
        is_demo = bool(settings.LARA_DEMO and data and data.get("synthetic"))
        if demo is True and not is_demo:
            raise AuthenticationError("Demo identity unavailable")
        if not password and is_demo and demo is not False:
            password = settings.DEMO_PASSWORD
        if (
            not data
            or not password
            or not verify_password(password, data.get("password_hash"))
            or not self.get_principal(principal_id)
        ):
            raise AuthenticationError("Invalid credentials or inactive account")
        now = datetime.now(timezone.utc)
        session = Session(
            session_id=f"sess_{secrets.token_urlsafe(32)}",
            principal_id=principal_id,
            tenant_id=data["tenant_id"],
            created_at=now.isoformat(),
            expires_at=(now + timedelta(seconds=settings.SESSION_MAX_AGE_SECONDS)).isoformat(),
        )
        record = session.model_dump(exclude={"session_id"})
        record["credential_version"] = data.get("credential_version", 1)
        key = ("sessions", session_key(session.session_id))
        self.audit.commit(
            {key: record},
            {key: None, ("principals", principal_id): data},
            self.audit.event(
                "SESSION_CREATED",
                principal_id,
                tenant_id=session.tenant_id,
                action="session.login",
                details={"demo": is_demo},
            ),
        )
        return session

    def bootstrap_principal(
        self,
        principal_id,
        display_name,
        roles,
        attributes,
        password_hash,
        tenant_id="demo-enterprise",
        force_reset=False,
        actor="system:bootstrap",
    ):
        if not password_hash or not re.fullmatch(
            r"pbkdf2_sha256\$\d+\$[\da-f]+\$[\da-f]{64}", password_hash
        ):
            raise ValueError("A valid salted password hash is required")
        if not all(
            re.fullmatch(r"[a-zA-Z0-9._-]{1,80}", value) for value in (tenant_id, principal_id)
        ):
            raise ValueError("Invalid tenant or principal ID")
        if not roles or not set(roles) <= {r.value for r in RoleEnum}:
            raise ValueError("Choose one or more valid roles")
        if not all(
            attributes.get(k) for k in ("clearance", "department", "project", "employment_status")
        ):
            raise ValueError("Missing principal attributes")
        key = ("principals", principal_id)
        existing = self.repo.get(*key)
        if existing and existing.get("tenant_id") != tenant_id:
            raise ConflictError("Principal IDs must be unique across workspaces")
        if existing and not force_reset:
            return {"status": "exists", "principal_id": principal_id, "action": "retained"}
        principal = {
            "principal_id": principal_id,
            "display_name": display_name,
            "roles": roles,
            "attributes": attributes,
            "tenant_id": tenant_id,
            "password_hash": password_hash,
            "credential_version": existing.get("credential_version", 1) + 1 if existing else 1,
            "updated_at": now_iso(),
        }
        event = self.audit.event(
            "PRINCIPAL_PROVISIONED",
            actor,
            tenant_id=tenant_id,
            action="principal.bootstrap",
            resource_id=principal_id,
            details={"roles": roles},
        )
        self.audit.commit({key: principal}, {key: existing}, event)
        return {
            "status": "reset" if existing else "created",
            "principal_id": principal_id,
            "action": "written",
        }

    def validate_session(self, session_id: str | None) -> Principal:
        if not session_id or len(session_id) > 160:
            raise AuthenticationError()
        sess = self.repo.get("sessions", session_key(session_id))
        if not sess or sess.get("invalidated") or not sess.get("expires_at"):
            raise AuthenticationError("Invalid or expired session")
        if datetime.now(timezone.utc) >= datetime.fromisoformat(sess["expires_at"]):
            raise AuthenticationError("Session expired")
        p = self.get_principal(sess["principal_id"])
        if (
            not p
            or p.tenant_id != sess.get("tenant_id")
            or p.credential_version != sess.get("credential_version")
        ):
            raise AuthenticationError("Session is no longer valid")
        p._session_id = session_id
        return p

    def invalidate_session(self, session_id: str):
        key = ("sessions", session_key(session_id))
        sess = self.repo.get(*key)
        if sess and not sess.get("invalidated"):
            self.audit.commit(
                {key: {**sess, "invalidated": True}},
                {key: sess},
                self.audit.event(
                    "SESSION_REVOKED",
                    sess["principal_id"],
                    tenant_id=sess["tenant_id"],
                    action="session.logout",
                ),
            )
