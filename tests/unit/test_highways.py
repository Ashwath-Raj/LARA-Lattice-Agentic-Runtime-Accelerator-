import json

import pytest

from backend.app.core.config import settings
from backend.app.core.errors import PolicyDeniedError
from backend.app.services.highways import HighwayResolver


def test_identity_is_checked_before_graph_or_version_lookup(repo, actor, monkeypatch):
    inactive = actor()
    inactive.attributes["employment_status"] = "inactive"

    def unexpected_read(*args, **kwargs):
        pytest.fail("A missing or inactive identity must not trigger a tenant read")

    resolver = HighwayResolver(repo)
    monkeypatch.setattr(repo, "get", unexpected_read)
    for subject in (None, inactive):
        with pytest.raises(PolicyDeniedError):
            resolver.resolve_routes(subject, "example")
        with pytest.raises(PolicyDeniedError):
            resolver.get_version(subject)


def test_highway_resolution_operator(repo, actor):
    route = HighwayResolver(repo).resolve_routes(actor(), "example")
    assert route["status"] == "RESOLVED"
    assert "source:vendor-contract" not in json.dumps(route)
    assert {"source:incident-log", "source:sop-current", "source:asset-registry"} <= set(
        route["permitted_sources"]
    )
    assert "tool:maintenance-request" not in route["permitted_tools"]
    assert "RESTRICTED_SOURCE" in {r["reason_code"] for r in route["excluded_candidates"]}
    assert sum(route["weights"].values()) == pytest.approx(1)
    for path in route["selected_paths"]:
        assert len(path["path"]) == len(set(path["path"]))
        assert len(path["edge_ids"]) <= settings.GRAPH_MAX_DEPTH
        assert 0 <= path["score"] <= 1
        assert all(
            path["score"] >= p["score"]
            for p in route["alternatives"]
            if p["capability"] == path["capability"]
        )


def test_highway_resolution_supervisor(repo, actor):
    resolver = HighwayResolver(repo)
    supervisor = resolver.resolve_routes(actor("supervisor"), "one")
    operator = resolver.resolve_routes(actor(), "two")
    assert "source:vendor-contract" in supervisor["permitted_sources"]
    assert "tool:maintenance-request" in supervisor["permitted_tools"]
    assert not set(operator["permitted_sources"]) - set(supervisor["permitted_sources"])
    assert "source:vendor-contract" not in operator["permitted_sources"]


def test_resource_availability_invalidates_cached_topology(repo, actor):
    resolver = HighwayResolver(repo)
    before = resolver.resolve_routes(actor(), "a")
    resolver.set_enabled(
        actor("admin"),
        "nodes",
        "source:sop-current",
        False,
        before["graph_version"],
        "Checking effective revision",
    )
    after = resolver.resolve_routes(actor(), "b")
    assert after["status"] == "BLOCKED"
    assert after["graph_version"] == before["graph_version"] + 1
    assert "source:sop-obsolete" not in after["permitted_sources"]


def test_bound_is_visible_and_cannot_bypass_missing_capabilities(repo, actor, monkeypatch):
    monkeypatch.setattr(settings, "GRAPH_MAX_PATHS", 1)
    route = HighwayResolver(repo).resolve_routes(actor(), "bounded")
    assert route["status"] == "BLOCKED"
    assert any(r["reason_code"] == "TRAVERSAL_BOUND" for r in route["excluded_candidates"])
