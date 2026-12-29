def test_list_agents(client, login):
    login()
    agents = client.get("/api/v1/agents").json()
    assert {row["agent_id"] for row in agents} == {
        "agent:research",
        "agent:analysis",
        "agent:verification",
    }


def test_agent_profile_versions_and_skills(client, login):
    login()
    for row in client.get("/api/v1/agents").json():
        path = "/api/v1/agents/" + row["agent_id"]
        assert client.get(path).json() == row
        assert client.get(path + "/skills").json() == row["skills"]
        versions = client.get(path + "/versions").json()
        current = [item for item in versions if item["status"] == "ACTIVE"]
        assert len(current) == 1
        assert current[0]["version_id"] == row["current_version"]
        assert current[0]["content_hash"] == row["content_hash"]
        assert "content" not in current[0]


def test_get_nonexistent_agent(client, login):
    login()
    response = client.get("/api/v1/agents/agent:missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
