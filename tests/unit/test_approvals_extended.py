import pytest

DECISION = {"decision": "APPROVE", "reason": "Reviewed this simulated package."}


def endpoint(task):
    return "/api/v1/approvals/" + task["approvals"][0]


def test_approvals_role_scoping(client, login, pending):
    assert not client.get(endpoint(pending)).json()["can_decide"]
    login("auditor")
    view = client.get(endpoint(pending)).json()
    assert view["redacted"] and "work_package" not in view and "evidence" not in view
    assert client.post(endpoint(pending) + "/decision", json=DECISION).status_code == 403
    assert client.get("/api/v1/approvals/unknown").status_code == 404


def test_separate_supervisor_is_required(client, login, investigation, wait_for_case):
    login("supervisor")
    task = wait_for_case(client.post("/api/v1/tasks", json=investigation))
    assert task["status"] == "AWAITING_APPROVAL"
    assert not client.get(endpoint(task)).json()["can_decide"]
    assert client.post(endpoint(task) + "/decision", json=DECISION).status_code == 403


def test_approval_conflict_on_already_cancelled(client, login, pending, repo):
    assert (
        client.post("/api/v1/tasks/" + pending["task_id"] + "/cancel", json={}).status_code == 200
    )
    login("supervisor")
    assert client.post(endpoint(pending) + "/decision", json=DECISION).status_code == 409
    assert not repo.list("maintenance_requests")


@pytest.mark.parametrize("change", ["version", "credential", "package"])
def test_stale_draft_cannot_produce_a_receipt(client, login, pending, repo, change):
    if change == "version":
        repo.update("graph_meta", "current", {"version": 2})
    elif change == "credential":
        repo.update("principals", pending["created_by"], {"credential_version": 2})
    else:
        result = repo.get("tasks", pending["task_id"])["result"]
        result["work_package"]["title"] = "Modified after verification"
        repo.update("tasks", pending["task_id"], {"result": result})
    login("supervisor")
    preview = client.get(endpoint(pending)).json()
    assert preview["approval_blocker"] and preview["can_decide"]
    assert client.post(endpoint(pending) + "/decision", json=DECISION).status_code in (403, 409)
    assert not repo.list("maintenance_requests")


def test_expired_approval_and_task_close_together(client, login, pending, repo):
    repo.update("approvals", pending["approvals"][0], {"expires_at": "2001-01-01T00:00:00+00:00"})
    login("supervisor")
    assert client.get(endpoint(pending)).json()["status"] == "EXPIRED"
    assert repo.get("tasks", pending["task_id"])["status"] == "EXPIRED"
    assert client.post(endpoint(pending) + "/decision", json=DECISION).status_code == 409
