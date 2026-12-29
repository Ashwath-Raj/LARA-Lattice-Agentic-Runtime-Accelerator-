import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings


def test_readiness_healthy_in_memory(client, login):
    login()
    assert client.get("/health/ready").status_code == 200
    profile = client.get("/api/v1/health/runtime").json()
    assert profile["repository"] == "memory"
    assert profile["model"]["status"] == "rules_only"
    assert profile["maintenance"] == "simulated"


def test_readiness_fails_when_principals_uninitialized(client, repo):
    repo._storage["principals"] = {}
    assert client.get("/health/ready").status_code == 503
    assert client.get("/health/live").status_code == 200


def test_readiness_fails_when_database_down(client, repo, monkeypatch):
    def down(*args, **kwargs):
        raise ConnectionError("private host diagnostic")

    monkeypatch.setattr(repo, "list", down)
    reply = client.get("/health/ready")
    assert reply.status_code == 503
    assert "private host" not in reply.text


@pytest.mark.parametrize(
    "invalid",
    [
        {"SECRET_KEY": None},
        {"COOKIE_SECURE": False},
        {"LARA_DEMO": True},
        {"LARA_REPOSITORY": "memory"},
    ],
)
def test_production_missing_mandatory_controls(invalid):
    config = dict(
        ENVIRONMENT="production",
        LARA_REPOSITORY="sqlite",
        LARA_MODEL_PROVIDER="rules",
        LARA_DEMO=False,
        COOKIE_SECURE=True,
        SECRET_KEY="z" * 48,
    )
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **(config | invalid))
