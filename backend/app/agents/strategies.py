"""The complete set of changes an evolution proposal can express."""

from datetime import date

OPTIONS = {
    "revision_check": {
        "target_type": "agent_prompt",
        "name": "Record a revision check",
        "diagnosis": "A procedure citation alone does not show which revision was checked.",
        "instruction": "Record the selected procedure ID, revision, status and effective date in the evidence review. Exclude a superseded procedure.",
    },
    "record_index": {
        "target_type": "skill",
        "name": "Index supporting records",
        "diagnosis": "Reviewers need a direct way to trace each reference to an exact source record.",
        "instruction": "Include a record index with the source ID and location of each supporting item. Do not infer missing record identifiers.",
    },
    "history_check": {
        "target_type": "planning",
        "name": "Compare prior maintenance",
        "diagnosis": "Repeat observations can be missed when prior work is reviewed only as background.",
        "instruction": "Compare the latest maintenance record to the new observation. Explicitly note when maintenance history is empty.",
    },
    "freshness_priority": {
        "target_type": "routing",
        "name": "Prioritise fresh evidence",
        "diagnosis": "Equally relevant permitted records can have different review dates.",
        "instruction": "Prefer recently verified evidence when choosing between otherwise comparable permitted paths. Preserve the original provenance.",
    },
}


def procedure_proof(procedures, as_of, controls):
    """Select only a currently effective procedure. The optional skill emits a check receipt."""
    current = []
    for item in procedures:
        try:
            effective = date.fromisoformat(item["effective_date"])
        except (KeyError, TypeError, ValueError):
            continue
        if (
            item.get("status") == "CURRENT"
            and item.get("revision")
            and item.get("document_id")
            and effective <= as_of
        ):
            current.append(item)
    if len(current) != 1:
        return None
    chosen = current[0]
    proof = {"revision": chosen["revision"]}
    if controls.get("revision_check"):
        proof.update({k: chosen[k] for k in ("document_id", "effective_date", "status")})
    return proof


def strategy_output(controls, evidence, procedure, as_of):
    summary = {}
    if controls.get("revision_check"):
        summary["procedure_check"] = procedure_proof([procedure], as_of, controls)
    if controls.get("record_index"):
        summary["record_index"] = [
            {"reference": k, "record": v["record"], "source_id": v["source_id"]}
            for k, v in evidence.items()
            if v.get("record")
        ]
    if controls.get("history_check"):
        past = [v for v in evidence.values() if v["source_id"] == "source:maintenance-history"]
        summary["prior_maintenance"] = {
            "records": len(past),
            "latest": past[0]["record"] if past else None,
        }
    return summary


def route_weights(controls):
    weights = {
        "relevance": 0.35,
        "trust": 0.25,
        "freshness": 0.2,
        "availability": 0.1,
        "cost_efficiency": 0.1,
    }
    if controls.get("freshness_priority"):
        weights.update(freshness=0.28, cost_efficiency=0.02)
    return weights


def plan_for_version(plan, agent, controls):
    if not controls.get("history_check"):
        return plan
    copy = plan.model_copy(deep=True)
    for step in copy.subtasks:
        if step.agent_id == agent:
            step.purpose += ". Compare with the most recent authorised maintenance record."
    return copy
