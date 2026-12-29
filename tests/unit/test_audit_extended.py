import pytest

from backend.app.core.errors import ConflictError


def test_audit_events_and_trace_query(client, pending, repo):
    trace_id = pending["trace_id"]
    events = client.get("/api/v1/audit/" + trace_id).json()
    assert events and {e["task_id"] for e in events} == {pending["task_id"]}
    assert all(e["request_id"] and e["trace_id"] == trace_id for e in events)
    assert events == client.get("/api/v1/audit", params={"trace_id": trace_id}).json()
    first = events[0]
    assert client.get("/api/v1/audit/events/" + first["event_id"]).json() == first
    with pytest.raises(ConflictError):
        repo.update("audit_events", first["event_id"], {"action": "altered"})


def test_audit_role_scoping(client, pending, login):
    login("auditor")
    events = client.get("/api/v1/audit/" + pending["trace_id"]).json()
    assert events and all(e.get("resource_id") is None for e in events)
    assert all("evidence" not in e["details"] for e in events)
    assert client.get("/api/v1/tasks/" + pending["task_id"] + "/bundle").status_code == 403


def test_measures_use_real_milestones(client, pending):
    task_id = pending["task_id"]
    feedback = {
        "kind": "CORRECTION",
        "target": "agent:analysis",
        "message": "Describe the uncertainty more clearly.",
    }
    assert client.post(f"/api/v1/tasks/{task_id}/feedback", json=feedback).status_code == 201
    report = client.get("/api/v1/audit/measures", params={"task_id": task_id}).json()
    assert report["attempts"] == report["synthetic_attempts"] == 1
    assert report["corrections"] == report["feedback"] == 1
    assert report["evidence"]["samples"] == report["package"]["samples"] == 1
    assert report["review"] == {"samples": 0, "median_ms": None}
    assert report["model_requests"] == 0
