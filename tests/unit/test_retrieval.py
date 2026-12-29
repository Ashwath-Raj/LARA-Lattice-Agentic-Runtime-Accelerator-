import pytest

from backend.app.core.errors import ConflictError, PolicyDeniedError
from backend.app.services.highways import HighwayResolver
from backend.app.services.retrieval import (
    DeterministicKnowledgeRetrievalEngine,
    compare_observations,
)

QUERY = "Review INC-204 on P-204 against the current procedure."


@pytest.fixture
def engine(repo):
    return DeterministicKnowledgeRetrievalEngine(repo)


def test_authorized_source_retrieval_operator(engine, actor):
    result = engine.retrieve(QUERY, actor())
    assert not result.issues
    assert result.procedure["revision"] == "3.2"
    assert result.procedure["status"] == "CURRENT"
    assert result.observations[0]["value"] == 7.2
    assert result.observations[0]["unit"] == "mm/s"
    assert all(len(e.provenance["sha256"]) == 64 for e in result.evidence)
    assert not {"source:vendor-contract", "source:sop-obsolete"} & {
        e.source_id for e in result.evidence
    }


def test_authorized_source_retrieval_supervisor(engine, actor):
    result = engine.retrieve(QUERY, actor("supervisor"))
    vendor = next(e for e in result.evidence if e.source_id == "source:vendor-contract")
    assert vendor.context_only and vendor.classification == "CONFIDENTIAL"


def test_cross_tenant_isolation_and_missing_identity(engine, actor, repo):
    route = HighwayResolver(repo).resolve_routes(actor(), "task")
    with pytest.raises(PolicyDeniedError):
        engine.retrieve(QUERY, actor("supervisor"), route=route)
    with pytest.raises(PolicyDeniedError):
        engine.retrieve(QUERY, None)
    repo.update("sources", "incidents", {"tenant_id": "other"})
    with pytest.raises(PolicyDeniedError):
        engine.retrieve(QUERY, actor())


def test_stale_route_is_rejected(engine, actor, repo):
    route = HighwayResolver(repo).resolve_routes(actor(), "task")
    repo.update("graph_meta", "current", {"version": 2})
    with pytest.raises(ConflictError):
        engine.retrieve(QUERY, actor(), route=route)


def test_source_unavailability_exclusion(engine, actor, repo):
    repo.update("graph_nodes", "source:incident-log", {"available": False})
    with pytest.raises(PolicyDeniedError):
        engine.retrieve(QUERY, actor())


def test_obsolete_sop_exclusion(engine, repo, actor):
    repo.update("sources", "sop-current", {"revision": "2.1", "status": "OBSOLETE"})
    result = engine.retrieve(QUERY, actor())
    assert result.issues and not result.procedure


def test_ranking_determinism(engine, actor):
    first = engine.retrieve(QUERY, actor())
    second = engine.retrieve(QUERY, actor())
    assert [e.evidence_id for e in first.evidence] == [e.evidence_id for e in second.evidence]
    assert first.ranking_explanation["route_id"] != second.ranking_explanation["route_id"]


def test_paged_catalogue_limits_before_disclosure(repo, actor, engine):
    row = repo.get("sources", "incidents")["records"][0]
    rows = [dict(row, incident_id=f"INC-{n}") for n in range(120)]
    rows.insert(0, dict(row, incident_id="INC-SECRET", department="other"))
    repo.update("sources", "incidents", {"records": rows})

    def reports(**args):
        return engine.catalogue(actor(), purpose="incident_investigation", **args)[
            "incident_investigation"
        ]

    assert len(reports()) == 100
    assert reports(offset=100)[0]["incident_id"] == "INC-100"
    assert reports(pin="INC-119")[0]["incident_id"] == "INC-119"
    assert len(reports(q="inc-11")) == 11
    assert not reports(q="secret")
    assert "observations" not in reports()[0]


def test_units_do_not_silently_convert(repo):
    asset = repo.get("sources", "assets")["records"][0]
    report = repo.get("sources", "incidents")["records"][0]
    report["observations"][0]["unit"] = "other"
    _, errors = compare_observations(report, asset)
    assert errors
