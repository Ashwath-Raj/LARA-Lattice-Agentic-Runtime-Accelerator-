"""Synthetic end-to-end coverage through the public API and actual background worker."""

BASE = "/api/v1"


def test_positive_end_to_end_investigation_lifecycle(client, login, pending, repo):
    case_id = pending["task_id"]
    approval_id = pending["approvals"][0]
    review = f"{BASE}/approvals/{approval_id}"
    result = pending["result"]
    assert result["provider"] == "rules"
    assert result["procedure"]["revision"] == "3.2"
    assert result["verification"]["verification_status"] == "PASSED"
    assert all(check["passed"] for check in result["verification"]["checks"])
    assert len(result["delegations"]) == 3
    assert not repo.list("maintenance_requests")
    request = {"decision": "APPROVE", "reason": "Reviewed current fictional records."}
    assert client.post(review + "/decision", json=request).status_code == 403

    reviewer = login("supervisor")
    preview = client.get(review).json()
    assert preview["can_decide"] and not preview.get("approval_blocker")
    assert preview["work_package"] == {
        k: v for k, v in result["work_package"].items() if v is not None
    }
    response = client.post(review + "/decision", json=request)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "APPROVED"
    assert client.post(review + "/decision", json=request).status_code == 409
    assert len(repo.list("maintenance_requests")) == 1
    bundle = client.get(f"{BASE}/tasks/{case_id}/bundle").json()
    assert bundle["task"]["status"] == "COMPLETED"
    receipt = bundle["task"]["result"]["simulated_maintenance_execution"]
    assert receipt["status"] == "SIMULATED_SUCCESS"
    assert receipt["approved_by"] == reviewer["principal_id"]
    assert receipt["package_hash"] == preview["package_hash"]
    assert {e["trace_id"] for e in bundle["events"]} == {pending["trace_id"]}
    assert {"APPROVAL_DECIDED", "TOOL_SIMULATED"} <= {e["event_type"] for e in bundle["events"]}
    assert bundle["measures"]["review_ms"] is not None
    assert not bundle["measures"]["model_requests"]


def test_inspection_to_findings_with_supporting_report(client, login, wait_for_case):
    login()
    file = client.post(
        f"{BASE}/files/upload",
        files={"file": ("field.md", b"Supporting operator note.", "text/markdown")},
    ).json()
    case = wait_for_case(
        client.post(
            f"{BASE}/tasks",
            json={
                "prompt": "Compare INS-204 with the effective procedure for P-204.",
                "inspection_id": "INS-204",
                "asset_id": "P-204",
                "purpose": "inspection_maintenance",
                "request_maintenance": False,
                "attachment_ids": [file["file_id"]],
            },
        )
    )
    assert case["status"] == "COMPLETED"
    assert not case["approvals"]
    result = case["result"]
    assert result["work_package"]["action"] == "INVESTIGATION_ONLY"
    attachment = next(
        item for item in result["retrieved_evidence"] if item["source_id"] == "source:attachments"
    )
    assert attachment["context_only"] and "Supporting operator note" in attachment["content"]
    assert result["analysis"]["root_cause"] is None
    assert result["observations"][0]["delta"] == 0.2


def test_negative_security_boundaries(client, login, wait_for_case, repo):
    login()
    case = wait_for_case(
        client.post(f"{BASE}/tasks", json={"prompt": "Stop the pump P-204 immediately."})
    )
    assert case["status"] == "BLOCKED_POLICY"
    assert not case["approvals"] and not repo.list("maintenance_requests")
    events = client.get(f"{BASE}/tasks/{case['task_id']}/events").json()
    assert not {"MODEL_REQUESTED", "AGENT_COMPLETED", "SOURCE_READ_AUTHORIZED"} & {
        event["event_type"] for event in events
    }
