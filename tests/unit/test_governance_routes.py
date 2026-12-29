import json


def test_governance_principals_admin_only(client, login):
    login()
    assert client.get("/api/v1/governance/principals").status_code == 403
    permissions = client.get("/api/v1/governance/permissions").json()
    assert list(permissions) == ["operator"]
    assert "maintenance_request.approve" not in permissions["operator"]
    login("admin")
    principals = client.get("/api/v1/governance/principals").json()
    assert len(principals) >= 4
    assert "password_hash" not in json.dumps(principals)


def test_governance_decisions_scoping(client, login):
    operator = login()
    req = {
        "principal_id": "usr_supervisor_01",
        "resource_id": "source:vendor-contract",
        "action": "source.read",
        "purpose": "incident_investigation",
    }
    assert client.post("/api/v1/policies/evaluate", json=req).status_code == 403
    req["principal_id"] = operator["principal_id"]
    assert client.post("/api/v1/policies/evaluate", json=req).json()["decision"] == "DENY"
    decisions = client.get("/api/v1/governance/decisions").json()
    assert decisions and all(row["principal_id"] == operator["principal_id"] for row in decisions)
    login("admin")
    req["principal_id"] = "usr_supervisor_01"
    assert client.post("/api/v1/policies/evaluate", json=req).json()["decision"] == "ALLOW"
    assert client.get("/api/v1/auth/me").json()["roles"] == ["runtime_admin"]
