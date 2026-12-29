"""Public operational records, with no session, file location or worker secrets."""

from typing import Literal

from pydantic import BaseModel, Field

from backend.app.domain.models import DelegationScope
from backend.app.services.retrieval import EvidenceItem


class ReportOption(BaseModel):
    asset_id: str
    incident_id: str | None
    inspection_id: str | None
    site: str
    reported_at: str


class Attachment(BaseModel):
    file_id: str
    filename: str
    size_bytes: int
    content_type: str
    created_at: str
    sha256: str
    extraction: str
    uploaded_by: str


class ProcedureReference(BaseModel):
    document_id: str
    revision: str
    effective_date: str
    status: Literal["CURRENT"]


class Observation(BaseModel):
    metric: str
    unit: str
    value: float | int
    threshold: float | int
    observed_at: str
    above_threshold: bool
    delta: float | int | None = None


class RecordedGrant(DelegationScope):
    objective: str
    output_schema: str
    evidence_ids: list[str]
    content_hash: str
    prompt_protocol: str | None = None


class AgentResult(BaseModel):
    agent: str
    version: str
    mode: Literal["rules", "model"]
    procedure_check: dict | None = None
    record_index: list[dict] | None = None
    prior_maintenance: dict | None = None


class Citation(BaseModel):
    claim: str
    evidence_id: str


class ResearchCitation(Citation):
    source_id: str
    location: str


class ResearchResult(AgentResult):
    references: list[str]
    evidence_ids: list[str]
    unresolved_questions: list[str]
    evidence: list[ResearchCitation]


class AnalysisResult(AgentResult):
    references: list[str]
    evidence_ids: list[str]
    hypotheses: list[str]
    observation_notes: list[str] | None = None
    facts: list[Citation]
    root_cause: str | None = None
    recommendation: str
    uncertainty: str


class Check(BaseModel):
    label: str
    passed: bool


class VerificationResult(AgentResult):
    verdict: Literal["PASS", "NEEDS_REVIEW", "FAIL"]
    coverage_valid: bool
    unsupported_claims: list[str]
    procedure_revision: str
    sop_revision_checked: bool
    sop_reference: str
    verification_status: Literal["PASSED", "NEEDS_REVIEW"]
    checks: list[Check]


class WorkPackage(BaseModel):
    title: str
    asset_id: str
    incident_id: str | None
    inspection_id: str | None
    recommendation: str
    uncertainty: str
    procedure: ProcedureReference
    observations: list[Observation]
    evidence_ids: list[str]
    verification_status: Literal["PASSED"]
    trace_id: str
    prepared_at: str
    action: Literal["SIMULATED", "INVESTIGATION_ONLY"]


class SimulatedReceipt(BaseModel):
    request_id: str
    tenant_id: str
    task_id: str
    trace_id: str
    status: Literal["SIMULATED_SUCCESS"]
    label: Literal["SIMULATED"]
    asset_id: str
    approval_id: str
    approved_by: str
    reason: str
    executed_at: str
    package_hash: str
    policy_decision_id: str


class InvestigationResult(BaseModel):
    action_status: str
    is_simulated: bool = True
    provider: str | None = None
    model: str | None = None
    inspection_id: str | None = None
    retrieved_evidence: list[EvidenceItem] = Field(default_factory=list)
    observations: list[Observation] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    procedure: ProcedureReference | None = None
    delegations: list[RecordedGrant] = Field(default_factory=list)
    research: ResearchResult | None = None
    analysis: AnalysisResult | None = None
    verification: VerificationResult | None = None
    work_package: WorkPackage | None = None
    approval_id: str | None = None
    simulated_maintenance_execution: SimulatedReceipt | None = None


class ApprovedMemory(BaseModel):
    memory_id: str
    task_id: str
    trace_id: str
    owner: str
    tenant_id: str
    classification: Literal["INTERNAL"]
    project: str
    department: str
    status: Literal["APPROVED"]
    asset_id: str
    created_at: str
    summary: str
    evidence_ids: list[str]
    approval_id: str
    expires_at: str
