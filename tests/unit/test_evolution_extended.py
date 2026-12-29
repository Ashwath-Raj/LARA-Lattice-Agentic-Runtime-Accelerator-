BASE = "/api/v1/evolution"
REQUEST = {"signal_id": "FAIL-RESEARCH-001", "strategy": "revision_check"}
REASON = {"reason": "Reviewed the synthetic candidate."}


def test_evolution_rejection_flow(client, login):
    login("admin")
    response = client.post(BASE + "/proposals", json=REQUEST)
    assert response.status_code == 201
    url = BASE + "/proposals/" + response.json()["proposal_id"]
    assert client.get(url).json()["evaluation_status"] == "PENDING"
    assert client.post(url + "/reject", json=REASON).json()["status"] == "REJECTED"
    assert client.post(url + "/evaluate", json={}).status_code == 409
    assert client.post(url + "/approve", json=REASON).status_code == 409


def test_evolution_rollback_flow(client, login):
    login("admin")
    assert (
        client.post(BASE + "/proposals", json={**REQUEST, "instruction": "new role"}).status_code
        == 422
    )
    row = client.post(BASE + "/proposals", json=REQUEST).json()
    url = BASE + "/proposals/" + row["proposal_id"]
    result = client.post(url + "/evaluate", json={}).json()
    assert result["evaluation_evidence"]["gate_passed"]
    assert client.post(url + "/approve", json=REASON).json()["status"] == "PROMOTED"
    restore = BASE + "/versions/" + row["candidate_version"] + "/rollback"
    body = {**REASON, "target_id": row["target_id"], "rollback_to_version": row["parent_version"]}
    assert client.post(restore, json=body).json()["status"] == "ROLLED_BACK"
    assert client.post(restore, json=body).status_code == 409
