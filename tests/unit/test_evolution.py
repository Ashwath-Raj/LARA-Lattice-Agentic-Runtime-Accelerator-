import pytest

from backend.app.core.errors import ConflictError, PolicyDeniedError, ValidationError
from backend.app.services.evolution import EvolutionService


@pytest.fixture
def evolution(repo, actor):
    return EvolutionService(repo), actor("admin")


@pytest.mark.parametrize(
    "strategy", ["revision_check", "record_index", "freshness_priority", "history_check"]
)
def test_evolution_proposal_and_evaluation_lifecycle(evolution, strategy):
    service, admin = evolution
    row = service.create_proposal(admin, "FAIL-RESEARCH-001", strategy)
    candidate = row["proposal_id"]
    assert row["status"] == "CANDIDATE_CREATED"
    assert row["parent_hash"] != row["content_hash"]
    with pytest.raises(ConflictError):
        service.approve_and_promote(admin, candidate, "No evidence yet.")
    result = service.evaluate_candidate(admin, candidate)
    assert result["status"] == "AWAITING_APPROVAL"
    assert result["evaluation_evidence"]["security_passed"]
    assert service.get_proposal(admin, candidate)["active_version"] == row["parent_version"]
    promoted = service.approve_and_promote(admin, candidate, "Evaluation and evidence reviewed.")
    assert promoted["status"] == "PROMOTED"
    restored = service.rollback(
        admin,
        row["candidate_version"],
        row["target_id"],
        row["parent_version"],
        "Restore prior behavior.",
    )
    assert restored["status"] == "ROLLED_BACK"
    assert service.get_proposal(admin, candidate)["active_version"] == row["parent_version"]


def test_operator_cannot_promote_evolution(evolution, actor):
    service, admin = evolution
    proposal = service.create_proposal(admin, "FAIL-RESEARCH-001", "record_index")
    with pytest.raises(PolicyDeniedError):
        service.approve_and_promote(actor(), proposal["proposal_id"], "Attempted by an operator.")


def test_candidate_cannot_modify_security_constitution(evolution):
    service, admin = evolution
    with pytest.raises(ValidationError):
        service.create_proposal(admin, "FAIL-RESEARCH-001", "change_roles")


def test_promotion_rejects_changed_evaluation_evidence(evolution, repo):
    service, admin = evolution
    proposal = service.create_proposal(admin, "FAIL-RESEARCH-001", "record_index")
    key = proposal["proposal_id"]
    service.evaluate_candidate(admin, key)
    repo.update("evolution_proposals", key, {"evaluation_hash": "modified"})
    with pytest.raises(ConflictError):
        service.approve_and_promote(admin, key, "This evidence changed.")
