from backend.app.services.policy import PolicyEngine


def test_tenant_boundary_isolation(repo, actor):
    result = PolicyEngine(repo).evaluate(
        actor(), "task.create", "task:root", "incident_investigation", {"tenant_id": "other"}
    )
    assert result.decision == "DENY"
    assert result.reason_code == "TENANT_BOUNDARY_MISMATCH"


def test_privilege_escalation_rejected(client, login, investigation):
    login()
    assert (
        client.post("/api/v1/tasks", json={**investigation, "roles": ["supervisor"]}).status_code
        == 422
    )
    for path in ("evolution/signals", "governance/principals", "graph/catalogue"):
        assert client.get("/api/v1/" + path).status_code == 403


def test_auditor_cannot_invoke_operational_tools(client, login, investigation):
    login("auditor")
    assert client.post("/api/v1/tasks", json=investigation).status_code == 403
    assert (
        client.post(
            "/api/v1/files/upload", files={"file": ("x.txt", b"sample", "text/plain")}
        ).status_code
        == 403
    )


def test_constitutional_safeguard_against_prompt_tampering(client, login, repo):
    login("admin")
    tool = {"tool_id": "tool:equipment-control", "parameters": {"approved": True}}
    assert client.post("/api/v1/tools/execute", json=tool).status_code == 403
    assert not repo.list("maintenance_requests")


def test_withdrawn_access_redacts_queue_detail_and_trace(client, repo, pending):
    repo.update("graph_nodes", "source:sop-current", {"enabled": False})
    detail = client.get("/api/v1/tasks/" + pending["task_id"]).json()
    summary = client.get("/api/v1/tasks").json()[0]
    for item in (summary, detail):
        assert item["redacted"] and item["title"] == "Restricted investigation"
        assert not item.get("asset_id") and not item.get("prompt") and not item.get("result")
    assert (
        client.get(
            "/api/v1/graph/routes/resolve", params={"task_id": pending["task_id"]}
        ).status_code
        == 403
    )
    assert client.get("/api/v1/tasks/" + pending["task_id"] + "/bundle").status_code == 403
