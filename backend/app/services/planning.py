"""Translate operational intent into a restricted set of registered capabilities."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.core.config import settings
from backend.app.core.errors import ValidationError

Purpose = Literal["incident_investigation", "inspection_maintenance"]
WORKFLOWS = {
    "incident_investigation": "workflow:incident-investigation",
    "inspection_maintenance": "workflow:inspection-maintenance",
}
SOURCES = {
    "incident_research": "incidents",
    "inspection_record": "inspections",
    "asset_context": "assets",
    "procedure_check": "sop-current",
    "maintenance_history": "maintenance_history",
    "commercial_context": "vendor_contracts",
    "attachments": "attachments",
    "reviewed_memory": "memory",
}
AGENTS = ("agent:research", "agent:analysis", "agent:verification")
CAPABILITIES = set(SOURCES) | {
    "research",
    "analysis",
    "verification",
    "evidence_synthesis",
    "revision_check",
    "calculation",
    "maintenance_review",
    "registered_check",
}


class Step(BaseModel):
    agent_id: Literal["agent:research", "agent:analysis", "agent:verification"]
    purpose: str
    depends_on: list[str] = Field(default_factory=list)


class WorkPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = "2.0"
    objective: str
    purpose: Purpose
    workflow_id: str
    incident_id: str | None
    inspection_id: str | None = None
    asset_id: str | None
    required_capabilities: list[str]
    optional_capabilities: list[str]
    subtasks: list[Step]
    proposed_actions: list[str]
    blocked_action: bool = False


def _identifier(pattern, text):
    values = set(re.findall(pattern, text.upper()))
    if len(values) > 1:
        raise ValidationError("Use one asset and one report per investigation")
    return next(iter(values), None)


def make_plan(
    prompt,
    *,
    incident_id=None,
    inspection_id=None,
    asset_id=None,
    purpose=None,
    request_maintenance=None,
    attachments=False,
    capabilities=None,
):
    text = prompt.strip()
    if len(text) < 3:
        raise ValidationError("Provide an operational request")
    # A scoped import may use multi-part IDs. Sentence-ending punctuation is
    # not part of the ID, and a reference inside another ID is not a second asset.
    prefix = r"(?<![A-Z0-9_.-])"
    suffix = r"[A-Z0-9]+(?:[_.-]+[A-Z0-9]+)*\b"
    inferred_incident = _identifier(prefix + "INC-" + suffix, text)
    inferred_inspection = _identifier(prefix + "INS-" + suffix, text)
    inferred_asset = _identifier(prefix + r"(?:P|FAN|PUMP|MTR|VALVE|MOTOR)-(?=\d)" + suffix, text)
    if (
        incident_id
        and inferred_incident
        and incident_id.upper() != inferred_incident
        or inspection_id
        and inferred_inspection
        and inspection_id.upper() != inferred_inspection
        or asset_id
        and inferred_asset
        and asset_id.upper() != inferred_asset
    ):
        raise ValidationError("The selected asset or report conflicts with the request")
    incident_id = (incident_id or inferred_incident or "").upper() or None
    inspection_id = (inspection_id or inferred_inspection or "").upper() or None
    asset_id = (asset_id or inferred_asset or "").upper() or None
    if not purpose:
        purpose = (
            "inspection_maintenance"
            if not incident_id
            and (inspection_id or re.search(r"\binspect(ion)?\b", text, re.IGNORECASE))
            else "incident_investigation"
        )
    if purpose not in WORKFLOWS:
        raise ValidationError("Unsupported work purpose")
    if (purpose == "incident_investigation" and inspection_id) or (
        purpose == "inspection_maintenance" and incident_id
    ):
        raise ValidationError("Choose one report that matches the selected workflow")
    if request_maintenance is None:
        request_maintenance = bool(
            purpose == "inspection_maintenance"
            or re.search(
                r"\b(maintenance|work[ -](order|package)|repair request)\b", text, re.IGNORECASE
            )
        )
    blocked = bool(
        re.search(
            r"\b(equipment\.control|actuate|shut ?down|start|stop|restart|switch off|control|disable)"
            r"\s*(?:the |this |a )?(?:physical )?(pump|motor|valve|equipment|plc|dcs|P-\d+|FAN-\d+)|"
            r"\b(equipment\.control|write to (?:the )?(?:PLC|DCS))\b",
            text,
            re.IGNORECASE,
        )
    )
    primary = "incident_research" if purpose == "incident_investigation" else "inspection_record"
    required = [
        "research",
        "analysis",
        "verification",
        "evidence_synthesis",
        "revision_check",
        primary,
        "asset_context",
        "procedure_check",
        "maintenance_history",
        "calculation",
    ]
    optional = []
    if not settings.GOBOXD_KILL_SWITCH and settings.GOBOXD_PROGRAMS:
        optional.append("registered_check")
    if purpose == "incident_investigation":
        optional.append("commercial_context")
        if re.search(r"\binspection (?:report|records?)\b", text, re.IGNORECASE):
            optional.append("inspection_record")
    if request_maintenance:
        optional.append("maintenance_review")
    if attachments:
        required.append("attachments")
    if re.search(
        r"\b(previous cases?|lessons?|precedents?|approved memory|prior cases?)\b",
        text,
        re.IGNORECASE,
    ):
        optional.append("reviewed_memory")
    if capabilities:
        if set(capabilities) - CAPABILITIES:
            raise ValidationError("Unknown route capability")
        optional.extend(cap for cap in capabilities if cap not in required)
    return WorkPlan(
        objective=text[:240],
        purpose=purpose,
        workflow_id=WORKFLOWS[purpose],
        asset_id=asset_id,
        incident_id=incident_id,
        inspection_id=inspection_id,
        required_capabilities=required,
        optional_capabilities=list(dict.fromkeys(optional)),
        subtasks=[
            Step(
                agent_id=AGENTS[0],
                purpose=f"Collect authorised {primary.replace('_', ' ')} and verify the applicable procedure",
            ),
            Step(
                agent_id=AGENTS[1],
                purpose="Compare observations with the asset record and separate facts from hypotheses",
                depends_on=[AGENTS[0]],
            ),
            Step(
                agent_id=AGENTS[2],
                purpose="Check citations, revisions, uncertainties and work scope",
                depends_on=[AGENTS[1]],
            ),
        ],
        proposed_actions=["maintenance_request.create_simulated"] if request_maintenance else [],
        blocked_action=blocked,
    )
