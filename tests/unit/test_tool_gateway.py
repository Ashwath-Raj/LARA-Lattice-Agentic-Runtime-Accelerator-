from datetime import UTC, datetime, timedelta
from hashlib import sha256
from unittest.mock import AsyncMock

import pytest

from backend.app.core.config import settings
from backend.app.core.errors import (
    ConflictError,
    NotFoundError,
    PolicyDeniedError,
    SandboxError,
    ValidationError,
)
from backend.app.tools.gateway import ToolGateway

SOURCE = "print(1)"
DIGEST = sha256(SOURCE.encode()).hexdigest()


@pytest.fixture
def registered(repo, actor, monkeypatch):
    monkeypatch.setattr(settings, "GOBOXD_KILL_SWITCH", False)
    monkeypatch.setattr(settings, "GOBOXD_PROGRAMS", {DIGEST: "py3"})
    p = actor()
    repo.set(
        "tasks",
        "active",
        {
            "task_id": "active",
            "trace_id": "sample",
            "tenant_id": p.tenant_id,
            "department": p.attributes["department"],
            "project": p.attributes["project"],
            "created_by": p.principal_id,
            "purpose": "incident_investigation",
            "credential_version": p.credential_version,
            "classification": "INTERNAL",
            "status": "DELEGATING",
            "deadline": (datetime.now(UTC) + timedelta(minutes=2)).isoformat(),
            "route": {
                "graph_version": 1,
                "status": "RESOLVED",
                "task_id": "active",
                "principal_id": p.principal_id,
                "purpose": "incident_investigation",
                "permitted_tools": ["tool:goboxd-sandbox", "tool:calculator-safe"],
            },
        },
    )
    service = AsyncMock()
    service.execute_run.return_value = {"status": "accepted", "tests": []}
    return ToolGateway(repo, goboxd_client=service)


@pytest.mark.parametrize("change", ["graph", "credentials", "purpose", "route"])
async def test_direct_tools_require_current_task_grant(registered, actor, repo, change):
    async def calculate():
        return await registered.execute_tool(
            "calculator.safe", {"expression": "1+2"}, actor(), "active"
        )

    assert (await calculate())["result"] == 3
    if change == "graph":
        repo.update("graph_meta", "current", {"version": 2})
    elif change == "credentials":
        repo.update("tasks", "active", {"credential_version": 100})
    elif change == "purpose":
        repo.update("tasks", "active", {"purpose": "inspection_maintenance"})
    else:
        route = repo.get("tasks", "active")["route"]
        repo.update("tasks", "active", {"route": {**route, "task_id": "other"}})
    with pytest.raises(ConflictError):
        await calculate()
    with pytest.raises(ConflictError):
        await registered.execute_tool("source.read_authorized", {}, actor(), "active")
    assert repo.list("audit_events", {"reason_code": "INACTIVE_TASK_GRANT"})


async def test_sandbox_execution_success(registered, actor):
    result = await registered.execute_sandbox(actor(), "active", "py3", SOURCE)
    assert result["content_hash"] == "sha256:" + DIGEST
    assert result["status"] == "accepted"
    payload = registered.goboxd.execute_run.call_args.args[0]
    assert payload["run"]["limits"]["wall_time_s"] <= 5


@pytest.mark.parametrize(
    "parameters",
    [
        {"language": "unknown"},
        {"source_filename": "../example.py"},
        {"flags": ["-O3"]},
        {"artifact_filename": "output/path"},
        {"tests": [{"stdin": "a"}] * 11},
    ],
)
async def test_sandbox_rejects_invalid_program_options(registered, actor, parameters):
    request = {"source": SOURCE, "language": "py3", **parameters}
    with pytest.raises(ValidationError):
        await registered.execute_sandbox(actor(), "active", **request)
    registered.goboxd.execute_run.assert_not_called()


async def test_sandbox_requires_exact_registration_and_task_owner(registered, actor, repo):
    with pytest.raises(PolicyDeniedError):
        await registered.execute_sandbox(actor(), "active", "py3", SOURCE + " ")
    with pytest.raises(PolicyDeniedError):
        await registered.execute_sandbox(actor("supervisor"), "active", "py3", SOURCE)
    with pytest.raises(NotFoundError):
        await registered.execute_sandbox(actor(), "absent", "py3", SOURCE)
    repo.update("tasks", "active", {"tenant_id": "other"})
    with pytest.raises(NotFoundError):
        await registered.execute_sandbox(actor(), "active", "py3", SOURCE)
    registered.goboxd.execute_run.assert_not_called()


async def test_sandbox_grant_does_not_survive_a_graph_change(registered, actor, repo):
    repo.update("graph_meta", "current", {"version": 2})
    with pytest.raises(PolicyDeniedError):
        await registered.execute_sandbox(actor(), "active", "py3", SOURCE)


async def test_kill_switch_blocks_gateway_and_client_by_default(repo, actor):
    assert settings.GOBOXD_KILL_SWITCH
    service = ToolGateway(repo)
    for role in ("operator", "admin", "supervisor"):
        with pytest.raises(PolicyDeniedError, match="disabled"):
            await service.execute_sandbox(actor(role), "active", "py3", SOURCE)
    with pytest.raises(SandboxError) as error:
        await service.goboxd.execute_run({})
    assert error.value.code == "KILL_SWITCH_ACTIVE"


def test_safe_calculator_pure_arithmetic(repo, actor):
    gateway = ToolGateway(repo)
    assert gateway.execute_calculator(actor(), "task", "12 / 3 + (7 - 2)")["result"] == 9
    with pytest.raises(PolicyDeniedError):
        gateway.execute_calculator(actor("auditor"), "task", "12 + 3")


@pytest.mark.parametrize("expression", ["value", "abs(5)", "4**2", "3/0", "True", "1" * 201])
def test_calculator_rejects_unsupported_expressions(repo, actor, expression):
    with pytest.raises(ValidationError):
        ToolGateway(repo).execute_calculator(actor(), "task", expression)


def test_tool_visibility(repo, actor):
    visible = ToolGateway(repo).list_tools(actor())
    ids = {tool["tool_id"] for tool in visible}
    assert "tool:calculator-safe" in ids
    assert not ids.intersection({"tool:equipment-control", "tool:goboxd-sandbox"})


def test_maintenance_request_requires_pending_draft_without_browser_grants(client, pending):
    data = {"tool_id": "tool:maintenance-request", "task_id": pending["task_id"]}
    post = "/api/v1/tools/execute"
    assert client.post(post, json=data).json()["status"] == "REQUIRE_APPROVAL"
    assert client.post(post, json={**data, "parameters": {"approved": True}}).status_code == 403
