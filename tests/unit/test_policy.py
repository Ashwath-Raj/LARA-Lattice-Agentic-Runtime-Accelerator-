import pytest

from backend.app.services.policy import PolicyEngine


@pytest.mark.parametrize(
    ("role", "resource", "purpose", "expected"),
    [
        ("operator", "source:vendor-contract", "incident_investigation", "DENY"),
        ("supervisor", "source:vendor-contract", "incident_investigation", "ALLOW"),
        ("supervisor", "source:vendor-contract", "inspection_maintenance", "DENY"),
        ("operator", "source:sop-current", "incident_investigation", "ALLOW"),
        ("operator", "source:sop-obsolete", "incident_investigation", "DENY"),
        ("auditor", "source:asset-registry", "incident_investigation", "DENY"),
    ],
)
def test_sources_require_role_purpose_and_clearance(repo, actor, role, resource, purpose, expected):
    assert (
        PolicyEngine(repo).evaluate(actor(role), "source.read", resource, purpose).decision
        == expected
    )


def test_fail_closed_on_missing_principal(repo):
    decision = PolicyEngine(repo).evaluate(
        None, "source.read", "source:sop-current", "incident_investigation"
    )
    assert decision.decision == "DENY"


def test_equipment_control_strictly_denied(repo, actor):
    for role in ("operator", "supervisor", "admin", "auditor"):
        decision = PolicyEngine(repo).evaluate(
            actor(role), "equipment.control", "tool:equipment-control", "incident_investigation"
        )
        assert decision.decision == "DENY" and decision.policy_id == "POL-CONST-001"


def test_maintenance_request_requires_approval(repo, actor):
    result = PolicyEngine(repo).evaluate(
        actor(),
        "maintenance_request.create_simulated",
        "tool:maintenance-request",
        "incident_investigation",
    )
    assert result.decision == "REQUIRE_APPROVAL"


def test_separation_of_duties_prevents_self_approval(repo, actor):
    p = actor("supervisor")
    review = {
        "tenant_id": p.tenant_id,
        "project": p.attributes["project"],
        "department": p.attributes["department"],
        "requested_by": p.principal_id,
        "approved": True,
    }
    result = PolicyEngine(repo).evaluate(
        p, "maintenance_request.approve", "tool:maintenance-request", "approval", review
    )
    assert result.decision == "DENY" and "SELF_APPROVAL" in result.reason_code
