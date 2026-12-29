BASE = "/api/v1/graph/"


def test_graph_summary_nodes_and_edges(client, login):
    login()
    overview = client.get(BASE + "summary").json()
    nodes = client.get(BASE + "nodes").json()
    edges = client.get(BASE + "edges").json()
    assert overview["node_count"] == len(nodes)
    assert overview["edge_count"] == len(edges)
    ids = {node["node_id"] for node in nodes}
    assert "source:vendor-contract" not in ids
    assert all(edge["source"] in ids and edge["target"] in ids for edge in edges)
    agents = client.get(BASE + "nodes?type=agent").json()
    assert agents and all(n["type"] == "agent" for n in agents)
    assert client.get(BASE + "version").json()["graph_version"] == overview["version"]


def test_graph_discovery_respects_workflow_purpose(client, login):
    login()
    suffix = "?purpose=inspection_maintenance"
    overview = client.get(BASE + "summary" + suffix).json()
    nodes = client.get(BASE + "nodes" + suffix).json()
    edges = client.get(BASE + "edges" + suffix).json()
    ids = {node["node_id"] for node in nodes}
    assert len(ids) == overview["node_count"]
    assert len(edges) == overview["edge_count"]
    assert "source:inspection-register" in ids
    assert "source:incident-log" not in ids
    assert all(edge["source"] in ids and edge["target"] in ids for edge in edges)


def test_recheck_logs_the_actor_without_leaking_expanded_access(client, login, pending):
    path = "/api/v1/tasks/" + pending["task_id"]
    original = client.get(path).json()["route"]
    supervisor = login("supervisor")
    fresh = client.get(BASE + "routes/resolve?task_id=" + pending["task_id"]).json()
    assert "source:vendor-contract" in fresh["permitted_sources"]
    login("operator")
    assert client.get(path).json()["route"] == original
    events = client.get(path + "/events").json()
    entry = next(row for row in events if row["event_type"] == "HIGHWAY_ROUTE_RECHECKED")
    assert entry["principal_id"] == supervisor["principal_id"]
    assert entry["details"]["route_id"] == fresh["route_id"]
    assert "source:vendor-contract" not in str(events)


def test_graph_routes_preview_has_no_task_side_effect(client, login):
    login()
    preview = client.post(
        BASE + "routes/preview",
        json={
            "intent": "Review inspection INS-204 for P-204.",
            "purpose": "inspection_maintenance",
            "attachments": True,
        },
    ).json()
    assert "source:attachments" in preview["permitted_sources"]
    assert "source:inspection-register" in preview["permitted_sources"]
    assert "source:incident-log" not in preview["permitted_sources"]
    assert client.get("/api/v1/tasks").json() == []


def test_graph_availability_requires_admin_and_current_version(client, login):
    login()
    endpoint = BASE + "nodes/source:sop-current/availability"
    data = {"enabled": False, "graph_version": 1, "reason": "Reviewing the procedure index."}
    assert client.post(endpoint, json=data).status_code == 403
    login("admin")
    assert client.post(endpoint, json=data).json()["graph_version"] == 2
    assert client.post(endpoint, json=data).status_code == 409
    login()
    route = client.post(BASE + "routes/preview", json={"intent": "Investigate INC-204"}).json()
    assert route["status"] == "BLOCKED"
    assert "procedure_check" in route["missing_capabilities"]
