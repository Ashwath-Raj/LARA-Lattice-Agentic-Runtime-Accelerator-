from backend.app.api.routes.tasks import orchestrator

BASE = "/api/v1/tasks"


def test_task_retry_and_idempotency(client, login, investigation, wait_for_case, repo):
    login()
    body = {**investigation, "request_maintenance": False}
    headers = {"Idempotency-Key": "one-inspection-only"}
    first = wait_for_case(client.post(BASE, json=body, headers=headers))
    assert first["status"] == "COMPLETED"
    duplicate = client.post(BASE, json=body, headers=headers)
    assert duplicate.json()["task_id"] == first["task_id"]
    assert len(repo.list("tasks")) == 1
    assert client.post(BASE, json=investigation, headers=headers).status_code == 409
    retry = wait_for_case(client.post(f"{BASE}/{first['task_id']}/run", json={}))
    assert retry["attempt"] == 2 and retry["previous_task_id"] == first["task_id"]
    assert first["trace_id"] != retry["trace_id"]


def test_unresolved_task_can_be_revised_without_overwriting_history(
    client, login, investigation, wait_for_case
):
    login()
    before = wait_for_case(
        client.post(
            BASE,
            json={
                **investigation,
                "prompt": "Review INC-777 on P-204 using the current procedure.",
                "incident_id": "INC-777",
            },
        )
    )
    assert before["status"] == "NEEDS_INPUT"
    base = f"{BASE}/{before['task_id']}"
    after = wait_for_case(client.post(base + "/revise", json=investigation))
    assert after["previous_task_id"] == before["task_id"] and after["status"] == "AWAITING_APPROVAL"
    assert client.get(base).json()["status"] == "NEEDS_INPUT"
    assert "FOLLOW_UP_CREATED" in {
        event["event_type"] for event in client.get(base + "/events").json()
    }


def test_task_cancel_queued_and_resume_sweep(client, login, investigation, monkeypatch, repo):
    login()
    monkeypatch.setattr(orchestrator, "schedule", lambda _: None)
    row = client.post(BASE, json=investigation).json()
    url = f"{BASE}/{row['task_id']}"
    assert row["status"] == "QUEUED"
    assert client.post(url + "/cancel", json={}).json()["status"] == "CANCELLED"
    orchestrator.execute_task_pipeline(row["task_id"])
    assert repo.get("tasks", row["task_id"])["status"] == "CANCELLED"
    assert client.post(url + "/cancel", json={}).status_code == 409


def test_task_events_timeline_and_role_scoping(client, login, pending):
    path = f"{BASE}/{pending['task_id']}"
    assert client.post(path + "/run", json={}).status_code == 409
    events = client.get(path + "/events").json()
    assert {e["event_type"] for e in events} >= {
        "TASK_CREATED",
        "HIGHWAY_ROUTE_RESOLVED",
        "TASK_PLANNED",
        "EVIDENCE_ASSEMBLED",
        "VERIFICATION_COMPLETED",
        "APPROVAL_REQUESTED",
    }
    login("auditor")
    assert client.get(BASE).json()[0]["redacted"] is True
    assert not client.get(path).json().get("result")
    assert client.post(path + "/cancel", json={}).status_code == 403
