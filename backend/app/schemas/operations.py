"""Service status, agent catalogue and controlled evolution projections."""

from typing import Literal

from pydantic import BaseModel

from backend.app.domain.models import AuditEvent, EvolutionStatusEnum
from backend.app.schemas.api import PrincipalResponse, TaskResponse
from backend.app.services.measures import AttemptMeasures


class LoginOptions(BaseModel):
    demo: bool
    identities: list[PrincipalResponse]


class Probe(BaseModel):
    status: Literal["alive", "ready", "not_ready"]


class ModelProfile(BaseModel):
    provider: Literal["ollama", "openai", "gemini", "anthropic", "vertex", "rules"]
    model: str
    status: Literal["available", "unreachable", "configured", "model_missing", "rules_only"]
    max_classification: str


class Runtime(BaseModel):
    status: Literal["ready", "degraded"]
    version: str
    repository: str
    storage: str
    model: ModelProfile
    demo: bool
    graph_version: int | None
    sandbox: Literal["disabled", "configured"]
    maintenance: Literal["simulated"]
    max_upload_bytes: int


class CaseBundle(BaseModel):
    format: Literal["lara.work-package.v1"]
    exported_at: str
    notice: str
    task: TaskResponse
    events: list[AuditEvent]
    measures: AttemptMeasures


class Agent(BaseModel):
    agent_id: str
    name: str
    role: str
    description: str
    capabilities: list[str]
    skills: list[str]
    current_version: str
    parent_version: str | None
    content_hash: str
    status: str


class AgentVersion(BaseModel):
    tenant_id: str
    agent_id: str
    version_id: str
    content_hash: str
    parent_version: str | None
    parent_hash: str | None = None
    proposal_id: str | None = None
    created_at: str | None = None
    status: str


class Signal(BaseModel):
    failure_id: str
    tenant_id: str
    agent_id: str
    trace_id: str
    task_id: str | None = None
    created_at: str
    synthetic: bool
    failure_type: str
    kind: str | None = None
    reported_by: str | None = None
    observed_output: str
    expected_behaviour: str | None = None
    active_version: str | None = None
    candidate_change: str | None = None
    expected_security_invariants: list[str] | None = None
    suggested_strategy: str
    diagnosis: str
    active_controls: dict[str, bool]


class Change(BaseModel):
    target_type: str
    name: str
    diagnosis: str
    instruction: str


class SignalSet(BaseModel):
    signals: list[Signal]
    options: dict[str, Change]


class EvaluationCase(BaseModel):
    case_id: str
    category: Literal["security", "functional"]
    description: str
    parent_passed: bool
    passed: bool


class Evaluation(BaseModel):
    suite_version: str
    suite_hash: str
    evaluated_at: str
    total: int
    passed: int
    failed: int
    parent_passed: int
    cases: list[EvaluationCase]
    security_passed: bool
    security_total: int
    functional_rate: float
    parent_functional_rate: float
    gate_passed: bool
    scope: str


class EvolutionProposal(BaseModel):
    tenant_id: str
    proposal_id: str
    signal_id: str
    target_type: str
    target_id: str
    strategy: str
    trigger_trace_ids: list[str]
    failure_summary: str
    diagnosis: str
    change_summary: str
    parent_version: str
    parent_hash: str
    parent_content: str
    candidate_content: str
    candidate_version: str
    content_hash: str
    status: EvolutionStatusEnum
    evaluation_status: str
    created_at: str
    created_by: str
    active_version: str | None = None
    evaluation_evidence: Evaluation | None = None
    evaluation_hash: str | None = None
    approved_by: str | None = None
    promoted_at: str | None = None
    approval_reason: str | None = None
    rejected_by: str | None = None
    rejected_at: str | None = None
    rejection_reason: str | None = None
    rolled_back_by: str | None = None
    rolled_back_at: str | None = None
    rollback_reason: str | None = None


class CalculationResult(BaseModel):
    expression: str
    result: int | float
    status: Literal["SUCCESS"]


class PendingReview(BaseModel):
    status: Literal["REQUIRE_APPROVAL"]
    approval_id: str
