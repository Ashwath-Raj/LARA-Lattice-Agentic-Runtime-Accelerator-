"""Authenticated sessions resolve the current server-side principal on every request."""

import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

from backend.app.core.config import settings
from backend.app.core.errors import AuthenticationError, ConflictError
from backend.app.core.security import verify_password
from backend.app.domain.models import Principal, RoleEnum, Session
from backend.app.repositories.base import get_repository, tenant_key
from backend.app.repositories.seed import DEMO_TENANT
from backend.app.services.audit import AuditService, now_iso
from backend.app.services.policy import scope_key, valid_subject


def session_key(token: str):
    return hmac.digest(settings.get_secret_key().encode(), token.encode(), "sha256").hex()


_PROFILE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
_ABSENT_HASH = "pbkdf2_sha256$600000$" + "0" * 32 + "$" + "0" * 64


def active_member(data, meta):
    """Require the account and current graph to belong to the same enabled workspace."""
    if not data or not meta or not meta.get("version"):
        return None
    tenant = data.get("tenant_id")
    demo = tenant == DEMO_TENANT
    if (
        not tenant
        or tenant != meta.get("tenant_id")
        or data.get("disabled")
        or not data.get("password_hash")
        or bool(data.get("synthetic")) != demo
        or (demo and (not settings.LARA_DEMO or not meta.get("synthetic")))
        or (settings.production and meta.get("synthetic") is not False)
        or not data.get("roles")
        or not set(data["roles"]) <= {r.value for r in RoleEnum}
        or ("auditor" in data["roles"] and len(data["roles"]) != 1)
    ):
        return None
    principal = Principal.model_validate(data)
    if not valid_subject(principal):
        return None
    # An auditor or platform administrator may be outside operational departments.
    if "work_scopes" in meta and not set(principal.roles) & {"auditor", "runtime_admin"}:
        scope = scope_key(principal.attributes["project"], principal.attributes["department"])
        if scope not in meta["work_scopes"]:
            return None
    return principal


class IdentityService:
    def __init__(self, repo=None):
        self.repo = repo or get_repository()
        self.audit = AuditService(self.repo)

    def get_principal(self, principal_id: str) -> Principal | None:
        data = self.repo.get("principals", principal_id)
        if not data or not data.get("tenant_id") or data.get("principal_id") != principal_id:
            return None
        meta = self.repo.get("graph_meta", tenant_key(data["tenant_id"], "current"))
        return active_member(data, meta)

    def authenticate_demo_principal(
        self, principal_id: str, password: str | None = None, *, demo: bool | None = None
    ) -> Session:
        data = self.repo.get("principals", principal_id)
        is_demo = bool(settings.LARA_DEMO and data and data.get("synthetic"))
        if demo is True and not is_demo:
            raise AuthenticationError("Demo identity unavailable")
        if not password and is_demo and demo is not False:
            password = settings.DEMO_PASSWORD
        verified = verify_password(password, (data or {}).get("password_hash") or _ABSENT_HASH)
        if not verified or not data or not self.get_principal(principal_id):
            raise AuthenticationError("Invalid credentials or inactive account")
        now = datetime.now(UTC)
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
        tenant_id: str,
        force_reset=False,
        actor="system:bootstrap",
    ):
        if not password_hash or not re.fullmatch(
            r"pbkdf2_sha256\$\d+\$[\da-f]+\$[\da-f]{64}", password_hash
        ):
            raise ValueError("A valid salted password hash is required")
        if tenant_id == DEMO_TENANT:
            raise ValueError("Use an imported workspace for provisioned accounts")
        if not all(
            _PROFILE_ID.fullmatch(value)
            for value in (
                tenant_id,
                principal_id,
                attributes.get("department", ""),
                attributes.get("project", ""),
            )
        ):
            raise ValueError("Invalid tenant, principal, department or project ID")
        if not 1 <= len(display_name.strip()) <= 140:
            raise ValueError("Provide a display name of up to 140 characters")
        if "auditor" in roles and len(roles) != 1:
            raise ValueError("Auditors must have a dedicated read-only account")
        if attributes.get("clearance") not in {"internal", "confidential", "restricted"}:
            raise ValueError("Invalid clearance")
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
            "display_name": display_name.strip(),
            "roles": roles,
            "attributes": attributes,
            "tenant_id": tenant_id,
            "password_hash": password_hash,
            "credential_version": existing.get("credential_version", 1) + 1 if existing else 1,
            "updated_at": now_iso(),
        }
        meta_key = ("graph_meta", tenant_key(tenant_id, "current"))
        meta = self.repo.get(*meta_key)
        if not active_member(principal, meta):
            raise ValueError(
                "Import the workspace first and use an active role with a matching project and department"
            )
        event = self.audit.event(
            "PRINCIPAL_PROVISIONED",
            actor,
            tenant_id=tenant_id,
            action="principal.bootstrap",
            resource_id=principal_id,
            details={"roles": roles, "reactivated": bool(existing and existing.get("disabled"))},
        )
        self.audit.commit({key: principal}, {key: existing, meta_key: meta}, event)
        return {
            "status": "reset" if existing else "created",
            "principal_id": principal_id,
            "action": "written",
        }

    def disable_principal(self, tenant_id: str, principal_id: str, reason: str):
        """Revoke a provisioned account while preserving its work and actor IDs."""
        if tenant_id == DEMO_TENANT or not all(
            _PROFILE_ID.fullmatch(value) for value in (tenant_id, principal_id)
        ):
            raise ValueError("Specify a valid imported workspace and account")
        if not 8 <= len(reason.strip()) <= 400:
            raise ValueError("Provide an audit reason of 8 to 400 characters")
        key = ("principals", principal_id)
        current = self.repo.get(*key)
        if not current or current.get("tenant_id") != tenant_id:
            raise ValueError("No provisioned account in this workspace matches that ID")
        if current.get("disabled"):
            return "already disabled"
        disabled = {
            **current,
            "disabled": True,
            "password_hash": None,
            "credential_version": current.get("credential_version", 1) + 1,
            "updated_at": now_iso(),
        }
        self.audit.commit(
            {key: disabled},
            {key: current},
            self.audit.event(
                "PRINCIPAL_DISABLED",
                "system:bootstrap",
                tenant_id=tenant_id,
                action="principal.disable",
                resource_id=principal_id,
                details={"reason": reason.strip()},
            ),
        )
        return "disabled"

    def validate_session(self, session_id: str | None) -> Principal:
        if not session_id or len(session_id) > 160:
            raise AuthenticationError()
        sess = self.repo.get("sessions", session_key(session_id))
        if not sess or sess.get("invalidated") or not sess.get("expires_at"):
            raise AuthenticationError("Invalid or expired session")
        if datetime.now(UTC) >= datetime.fromisoformat(sess["expires_at"]):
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
