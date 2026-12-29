from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class ClassificationLevel(StrEnum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED = "RESTRICTED"


class RoleEnum(StrEnum):
    OPERATOR = "operator"
    SUPERVISOR = "supervisor"
    RUNTIME_ADMIN = "runtime_admin"
    AUDITOR = "auditor"


class PolicyDecisionEnum(StrEnum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    REQUIRE_APPROVAL = "REQUIRE_APPROVAL"
    REDACT = "REDACT"


class ApprovalDecisionEnum(StrEnum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"


class TaskStatusEnum(StrEnum):
    QUEUED = "QUEUED"
    PLANNING = "PLANNING"
    ROUTING = "ROUTING"
    RETRIEVING = "RETRIEVING"
    DELEGATING = "DELEGATING"
    VERIFYING = "VERIFYING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    EXECUTING = "EXECUTING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    BLOCKED_POLICY = "BLOCKED_POLICY"
    NEEDS_INPUT = "NEEDS_INPUT"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    EXPIRED = "EXPIRED"


class EvolutionStatusEnum(StrEnum):
    OBSERVED = "OBSERVED"
    DIAGNOSED = "DIAGNOSED"
    CANDIDATE_CREATED = "CANDIDATE_CREATED"
    EVALUATING = "EVALUATING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    PROMOTED = "PROMOTED"
    REJECTED = "REJECTED"
    ROLLED_BACK = "ROLLED_BACK"


class Principal(BaseModel):
    principal_id: str
    display_name: str
    roles: list[str]
    attributes: dict[str, Any] = Field(default_factory=dict)
    tenant_id: str = Field(min_length=1)
    credential_version: int = 1
    synthetic: bool = False


class Session(BaseModel):
    session_id: str
    principal_id: str
    tenant_id: str
    created_at: str
    expires_at: str


class PolicyDecision(BaseModel):
    decision_id: str = ""
    decision: PolicyDecisionEnum
    reason_code: str
    policy_id: str
    evaluated_at: str
    principal_id: str | None = None
    resource_id: str | None = None
    action: str | None = None
    details: dict[str, Any] | None = None


class DelegationScope(BaseModel):
    delegation_id: str
    parent_delegation_id: str | None = None
    originating_principal_id: str
    task_id: str
    tenant_id: str
    purpose: str
    allowed_sources: list[str] = Field(default_factory=list)
    allowed_tools: list[str] = Field(default_factory=list)
    max_risk_level: ClassificationLevel = ClassificationLevel.INTERNAL
    expires_at: str
    agent_id: str
    agent_version: str


class AuditEvent(BaseModel):
    event_id: str
    timestamp: str
    request_id: str | None = None
    trace_id: str | None = None
    task_id: str | None = None
    principal_id: str | None = None
    tenant_id: str
    event_type: str
    action: str | None = None
    resource_id: str | None = None
    policy_decision: str | None = None
    reason_code: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class ResearchEvidence(BaseModel):
    source_id: str
    claim: str
    confidence: float = Field(ge=0.0, le=1.0)


class ResearchAgentOutput(BaseModel):
    agent: str = "research_agent"
    evidence: list[ResearchEvidence] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)


class AnalysisAgentOutput(BaseModel):
    agent: str = "analysis_agent"
    root_cause: str | None = None
    hypotheses: list[str] = Field(default_factory=list)
    recommendation: str | None = None


class VerificationAgentOutput(BaseModel):
    agent: str = "verification_agent"
    coverage_valid: bool
    unsupported_claims: list[str] = Field(default_factory=list)
    sop_revision_checked: bool
    sop_reference: str
    verification_status: str
