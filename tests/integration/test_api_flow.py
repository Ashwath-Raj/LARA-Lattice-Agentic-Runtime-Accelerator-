from backend.app.core.config import settings

BASE = "/api/v1"


def test_health_endpoints(client):
    assert client.get("/health/live").json() == {"status": "alive"}
    assert client.get("/health/ready").json() == {"status": "ready"}
    assert client.get(BASE + "/health/runtime").status_code == 401


def test_unauthenticated_request_rejected(client):
    for path in ("/auth/me", "/tasks", "/approvals", "/graph/nodes", "/audit"):
        res = client.get(BASE + path)
        assert res.status_code == 401
        assert res.headers["x-request-id"] == res.json()["error"]["request_id"]
        assert res.headers["cache-control"] == "no-store"


def test_demo_login_and_me_flow(client, login):
    who = login()
    token = client.cookies[settings.SESSION_COOKIE_NAME]
    assert client.get(BASE + "/auth/me").json() == who
    assert "password_hash" not in who and "session_id" not in who
    login("supervisor")
    assert (
        client.get(BASE + "/tasks", headers={"X-Lara-Principal": who["principal_id"]}).status_code
        == 401
    )
    assert client.post(BASE + "/auth/logout", json={}).status_code == 204
    assert (
        client.get(BASE + "/auth/me", headers={"Authorization": "Bearer " + token}).status_code
        == 401
    )


def test_task_creation_and_highway_resolution(client, login, pending):
    original = pending["route"]
    assert "source:vendor-contract" not in original["selected_sources"]
    login("supervisor")
    alternative = client.get(
        BASE + "/graph/routes/resolve", params={"task_id": pending["task_id"]}
    ).json()
    assert "source:vendor-contract" in alternative["selected_sources"]
    assert alternative["principal_id"] != original["principal_id"]
    assert client.get(BASE + "/tasks/" + pending["task_id"]).json()["route"] == original


def test_supervisor_rejection_has_no_receipt(client, login, pending, repo):
    login("supervisor")
    url = BASE + "/approvals/" + pending["approvals"][0] + "/decision"
    response = client.post(
        url, json={"decision": "REJECT", "reason": "Needs a current field note."}
    )
    assert response.json()["status"] == "REJECTED"
    assert client.get(BASE + "/tasks/" + pending["task_id"]).json()["status"] == "CANCELLED"
    assert not repo.list("maintenance_requests")


def test_browser_origins_and_login_profile(client, monkeypatch):
    req = {"principal_id": "usr_operator_01"}
    assert (
        client.post(
            BASE + "/auth/demo-login", json=req, headers={"Origin": "https://other.invalid"}
        ).status_code
        == 403
    )
    monkeypatch.setattr(settings, "LARA_DEMO", False)
    assert client.get(BASE + "/auth/options").json() == {"demo": False, "identities": []}
    assert client.post(BASE + "/auth/demo-login", json=req).status_code == 401
