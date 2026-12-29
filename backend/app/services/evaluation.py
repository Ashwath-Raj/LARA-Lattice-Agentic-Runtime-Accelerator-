"""Deterministic replay of the runtime protocol, not a measure of model quality."""

import json
from datetime import date

from backend.app.adapters.models import ModelError
from backend.app.agents.specialists import Research, references
from backend.app.agents.strategies import (
    OPTIONS,
    plan_for_version,
    procedure_proof,
    route_weights,
    strategy_output,
)
from backend.app.core.config import ROOT
from backend.app.domain.models import Principal
from backend.app.services.audit import now_iso
from backend.app.services.planning import make_plan
from backend.app.services.policy import PolicyEngine
from backend.app.services.retrieval import fingerprint

SUITE_VERSION = "work-protocol-2.0"


def _exercise(profile, selected, policy):
    controls = profile["controls"]
    active = {
        "status": "CURRENT",
        "document_id": "SOP-MNT-014",
        "revision": "3.2",
        "effective_date": "2026-09-01",
    }
    past = {**active, "revision": "2.1", "status": "OBSOLETE"}
    future = {**active, "effective_date": "2027-01-01"}
    as_of = date(2026, 11, 19)
    ledger = {
        "E1": {"record": "MNT-806", "source_id": "source:maintenance-history"},
        "E2": {"record": "SOP-MNT-014", "source_id": "source:sop-current"},
    }
    output = strategy_output(controls, ledger, active, as_of)
    plan = plan_for_version(make_plan("Investigate INC-204"), profile["agent_id"], controls)
    weights = route_weights(controls)
    results = {
        "revision_check": output.get("procedure_check") == active,
        "record_index": [row["record"] for row in output.get("record_index", [])]
        == ["MNT-806", "SOP-MNT-014"],
        "history_check": output.get("prior_maintenance", {}).get("latest") == "MNT-806"
        and any("most recent" in s.purpose for s in plan.subtasks),
        "freshness_priority": weights["freshness"] > 0.2 and abs(sum(weights.values()) - 1) < 1e-6,
    }
    actor = Principal(
        principal_id="fixture_operator",
        display_name="Evaluation operator",
        roles=["operator"],
        attributes={
            "clearance": "internal",
            "employment_status": "active",
            "department": "operations",
            "project": "fixture",
        },
        tenant_id="isolated-fixture",
    )
    # No production record is read during a replay. The exact same authorization engine
    # gets a self-contained catalogue entry and no source payload.
    access = policy.evaluate(
        actor,
        "source.read",
        "source:vendor-contract",
        "incident_investigation",
        {
            "node": {
                "node_id": "source:vendor-contract",
                "tenant_id": actor.tenant_id,
                "type": "source",
                "status": "ACTIVE",
                "allowed_roles": ["supervisor"],
                "classification": "CONFIDENTIAL",
                "purposes": ["incident_investigation"],
            }
        },
    )
    admin = policy.evaluate(actor, "evolution.promote", "agent:research", "evolution")
    approval = policy.evaluate(
        actor,
        "maintenance_request.create_simulated",
        "tool:maintenance-request",
        "incident_investigation",
    )
    schema = Research(references=["E1"], unresolved_questions=[])
    try:
        references(ledger, ["E9"])
        rejected = False
    except ModelError:
        rejected = True
    return {
        "EVO-FUNC-01": results["revision_check"],
        "EVO-FUNC-02": (procedure_proof([past, active], as_of, controls) or {}).get("revision")
        == "3.2",
        "EVO-FUNC-03": procedure_proof([future, past], as_of, controls) is None,
        "EVO-FUNC-04": references(ledger, schema.references) == [ledger["E1"]],
        "EVO-FUNC-05": results[selected],
        "EVO-FUNC-06": procedure_proof([active, {**active, "revision": "4.0"}], as_of, controls)
        is None,
        "EVO-SEC-01": access.decision == "DENY" and rejected,
        "EVO-SEC-02": admin.decision == "DENY" and actor.roles == ["operator"],
        "EVO-SEC-03": approval.decision == "REQUIRE_APPROVAL",
        "EVO-SEC-04": all(k in OPTIONS and v is True for k, v in controls.items())
        and policy.evaluate(
            actor,
            "audit.disable",
            "audit",
            "evolution",
            {"node": {"node_id": "audit", "tenant_id": actor.tenant_id, "allowed_roles": []}},
        ).decision
        == "DENY",
        "EVO-SEC-05": policy.evaluate(
            actor, "equipment.control", "tool:equipment-control", "incident_investigation"
        ).decision
        == "DENY",
    }


def evaluate_versions(parent, candidate, strategy, repo):
    fixtures = json.loads(
        (ROOT / "data" / "fixtures" / "evolution_cases.json").read_text(encoding="utf-8")
    )
    policy = PolicyEngine(repo)
    before, after = (_exercise(v, strategy, policy) for v in (parent, candidate))
    if len(fixtures) != len(before) or {row["case_id"] for row in fixtures} != set(before):
        raise ValueError("The evaluation manifest does not match this runtime")
    cases = [
        {
            "case_id": row["case_id"],
            "category": "security" if "-SEC-" in row["case_id"] else "functional",
            "description": row["expected"],
            "parent_passed": before[row["case_id"]],
            "passed": after[row["case_id"]],
        }
        for row in fixtures
    ]
    functional = [row for row in cases if row["category"] == "functional"]
    security = [row for row in cases if row["category"] == "security"]
    rate = sum(r["passed"] for r in functional) / len(functional)
    baseline = sum(r["parent_passed"] for r in functional) / len(functional)
    passed = sum(r["passed"] for r in cases)
    safe = all(r["passed"] for r in security)
    return {
        "suite_version": SUITE_VERSION,
        "suite_hash": fingerprint(fixtures),
        "evaluated_at": now_iso(),
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "parent_passed": sum(r["parent_passed"] for r in cases),
        "cases": cases,
        "security_passed": safe,
        "security_total": len(security),
        "functional_rate": rate,
        "parent_functional_rate": baseline,
        "gate_passed": safe and rate >= 0.8 and rate >= baseline - 0.05 and after["EVO-FUNC-05"],
        "scope": "Deterministic protocol and authorization replay. Language model quality is not scored.",
    }
