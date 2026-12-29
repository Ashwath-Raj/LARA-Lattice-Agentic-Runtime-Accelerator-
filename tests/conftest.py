"""Exercise the same API against an isolated store, without using a workstation profile."""

import os
from contextlib import chdir
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


def load_runtime():
    """Import module-level repositories before collection, away from any root .env."""
    with TemporaryDirectory() as directory, chdir(directory):
        env = {
            name: value
            for name, value in os.environ.items()
            if name in {"HOME", "USERPROFILE", "SystemRoot", "WINDIR", "PATH", "TMPDIR"}
        }
        env.update(
            ENVIRONMENT="test",
            LARA_DEMO="true",
            LARA_STORAGE="local",
            LARA_REPOSITORY="memory",
            LARA_MODEL_PROVIDER="rules",
            LARA_DATA_DIR=directory,
            GOBOXD_KILL_SWITCH="true",
        )
        with patch.dict(os.environ, env, clear=True):
            from backend.app.api.routes import auth, graph, tasks
            from backend.app.main import app

            return app, auth, graph, tasks


app, auth, graph, tasks = load_runtime()
seed = deepcopy(tasks.repo._storage)


@pytest.fixture(autouse=True)
def repo(tmp_path: Path, monkeypatch):
    from backend.app.adapters.storage import get_storage_adapter
    from backend.app.core.config import settings

    monkeypatch.setattr(settings, "LARA_DATA_DIR", tmp_path)
    get_storage_adapter.cache_clear()
    tasks.orchestrator.stop_workers(wait=True)
    tasks.repo._storage = deepcopy(seed)
    auth._attempts.clear()
    graph.highways._cache.clear()
    tasks.orchestrator.highways._cache.clear()
    tasks.orchestrator.start_workers()
    try:
        yield tasks.repo
    finally:
        tasks.orchestrator.stop_workers(wait=True)
        get_storage_adapter.cache_clear()


@pytest.fixture
def client():
    with TestClient(app) as session:
        yield session


@pytest.fixture
def login(client):
    def authenticate(role="operator"):
        response = client.post("/api/v1/auth/demo-login", json={"principal_id": f"usr_{role}_01"})
        assert response.status_code == 200, response.text
        return response.json()["principal"]

    return authenticate


@pytest.fixture
def actor(repo):
    from backend.app.services.identity import IdentityService

    def resolve(role="operator"):
        p = IdentityService(repo).get_principal(f"usr_{role}_01")
        assert p is not None
        return p

    return resolve


@pytest.fixture
def investigation():
    return {
        "purpose": "incident_investigation",
        "prompt": "Investigate INC-204 on P-204 and compare the current procedure.",
        "incident_id": "INC-204",
        "asset_id": "P-204",
        "request_maintenance": True,
    }


@pytest.fixture
def wait_for_case(client):
    from backend.app.services.workflow import RUNNING

    def wait(response):
        assert response.status_code == 202, response.text
        identifier = response.json()["task_id"]
        deadline = monotonic() + 10
        while monotonic() < deadline:
            current = client.get(f"/api/v1/tasks/{identifier}")
            assert current.status_code == 200, current.text
            row = current.json()
            if row["status"] not in RUNNING:
                return row
            sleep(0.02)
        pytest.fail(f"Worker did not finish {identifier} in time")

    return wait


@pytest.fixture
def pending(client, login, investigation, wait_for_case):
    login()
    task = wait_for_case(client.post("/api/v1/tasks", json=investigation))
    assert task["status"] == "AWAITING_APPROVAL", task.get("error")
    return task
