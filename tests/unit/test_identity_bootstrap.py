import pytest

from backend.app.core.errors import AuthenticationError, ConflictError
from backend.app.core.security import hash_password
from backend.app.services.identity import IdentityService

PASSWORD = "temporary synthetic example"


@pytest.fixture
def account(repo):
    repo.set(
        "graph_meta", "private|current", {"tenant_id": "private", "version": 1, "synthetic": False}
    )
    service = IdentityService(repo)
    args = dict(
        principal_id="example-operator",
        display_name="Example Operator",
        roles=["operator"],
        attributes={
            "project": "plant",
            "department": "operations",
            "clearance": "internal",
            "employment_status": "active",
        },
        tenant_id="private",
        password_hash=hash_password(PASSWORD),
    )
    return service, args


def test_auth_missing_principal_rejected(account):
    service, args = account
    with pytest.raises(AuthenticationError):
        service.authenticate_demo_principal(args["principal_id"], PASSWORD)


def test_auth_incorrect_or_missing_password_hash_rejected(repo, account):
    service, args = account
    service.bootstrap_principal(**args)
    with pytest.raises(AuthenticationError):
        service.authenticate_demo_principal(args["principal_id"], "wrong")
    repo.update("principals", args["principal_id"], {"password_hash": None})
    with pytest.raises(AuthenticationError):
        service.authenticate_demo_principal(args["principal_id"], PASSWORD)


def test_bootstrap_idempotency_rotation_and_audit(repo, account):
    service, args = account
    assert service.bootstrap_principal(**args)["status"] == "created"
    assert service.bootstrap_principal(**args)["status"] == "exists"
    session = service.authenticate_demo_principal(args["principal_id"], PASSWORD)
    assert service.validate_session(session.session_id).tenant_id == "private"
    assert not repo.get("sessions", session.session_id)
    assert service.bootstrap_principal(**args, force_reset=True)["status"] == "reset"
    with pytest.raises(AuthenticationError):
        service.validate_session(session.session_id)
    events = repo.list(
        "audit_events", {"tenant_id": "private", "event_type": "PRINCIPAL_PROVISIONED"}
    )
    assert len(events) == 2 and args["password_hash"] not in str(events)


def test_disable_blocks_sessions_and_reactivation_requires_new_credentials(repo, account):
    service, args = account
    service.bootstrap_principal(**args)
    user = args["principal_id"]
    token = service.authenticate_demo_principal(user, PASSWORD).session_id
    with pytest.raises(ValueError):
        service.disable_principal("other", user, "Example offboarding")
    service.disable_principal("private", user, "Example offboarding")
    assert not repo.get("principals", user)["password_hash"]
    assert service.bootstrap_principal(**args)["status"] == "exists"
    with pytest.raises(AuthenticationError):
        service.authenticate_demo_principal(user, PASSWORD)
    with pytest.raises(AuthenticationError):
        service.validate_session(token)
    service.bootstrap_principal(
        **{**args, "password_hash": hash_password("new example password")}, force_reset=True
    )
    assert service.get_principal(user).credential_version == 3
    with pytest.raises(AuthenticationError):
        service.validate_session(token)
    events = repo.list("audit_events", {"event_type": "PRINCIPAL_DISABLED"})
    assert len(events) == 1 and events[0]["resource_id"] == user


def test_bootstrap_refuses_missing_workspace_or_unknown_operations_scope(repo, account):
    service, args = account
    with pytest.raises(ValueError):
        service.bootstrap_principal(**{**args, "tenant_id": "unknown"})
    repo.update("graph_meta", "private|current", {"work_scopes": []})
    with pytest.raises(ValueError):
        service.bootstrap_principal(**args)
    assert repo.get("principals", args["principal_id"]) is None


def test_auth_tenant_isolation(repo, account):
    service, args = account
    service.bootstrap_principal(**args)
    with pytest.raises(ConflictError):
        service.bootstrap_principal(**{**args, "tenant_id": "other"}, force_reset=True)
    with pytest.raises(AuthenticationError):
        service.authenticate_demo_principal(args["principal_id"], PASSWORD, demo=True)
    repo.update("graph_meta", "private|current", {"tenant_id": "other"})
    assert service.get_principal(args["principal_id"]) is None
