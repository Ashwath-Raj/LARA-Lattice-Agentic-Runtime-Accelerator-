from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from backend.app.domain.models import (
    ApprovalDecisionEnum,
    PolicyDecisionEnum,
    TaskStatusEnum,
)
from backend.app.schemas.highways import RouteResolveResponse
from backend.app.schemas.work import (
    Attachment,
    InvestigationResult,
    VerificationResult,
    WorkPackage,
)
from backend.app.services.planning import Purpose, WorkPlan
from backend.app.services.retrieval import EvidenceItem


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str
    trace_id: str | None = None
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class DemoLoginRequest(BaseModel):
    principal_id: str = Field(pattern=r"^[a-zA-Z0-9._-]{1,80}$")
    password: str | None = Field(
        default=None, max_length=512, validation_alias=AliasChoices("password", "demo_password")
    )


class PrincipalResponse(BaseModel):
    tenant_id: str
    synthetic: bool = False
    principal_id: str
    display_name: str
    roles: list[str]
    attributes: dict[str, Any]


class DemoLoginResponse(BaseModel):
    principal: PrincipalResponse
    session_expires_at: str
    # Top-level fields for backwards compatibility
    principal_id: str | None = None
    display_name: str | None = None
    roles: list[str] | None = None
    attributes: dict[str, Any] | None = None


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    purpose: Purpose | None = None
    asset_id: str | None = Field(None, pattern=r"^[a-zA-Z0-9_.-]{1,64}$")
    request_maintenance: bool | None = None
    title: str | None = Field(default=None, max_length=120)
    prompt: str = Field(
        validation_alias=AliasChoices("prompt", "task_intent"), min_length=10, max_length=4000
    )
    incident_id: str | None = Field(None, pattern=r"^[a-zA-Z0-9_.-]{1,64}$")
    inspection_id: str | None = Field(None, pattern=r"^[a-zA-Z0-9_.-]{1,64}$")
    attachment_ids: list[str] | None = Field(default_factory=list, max_length=5)


class ToolExecuteRequest(BaseModel):
    tool_id: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    task_id: str | None = None


class TaskAccepted(BaseModel):
    task_id: str
    status: TaskStatusEnum
    trace_id: str
    created_at: str


class TaskResponse(BaseModel):
    memory_id: str | None = None
    purpose: Purpose
    tenant_id: str
    project: str
    department: str
    owner_name: str
    synthetic: bool
    attempt: int
    classification: str
    previous_task_id: str | None = None
    active_agent: str | None = None
    agent_versions: dict[str, str] = Field(default_factory=dict)
    request_maintenance: bool
    request_id: str
    asset_id: str | None = None
    incident_id: str | None = None
    inspection_id: str | None = None
    redacted: bool = False
    attachment_ids: list[str] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    error: dict | None = None
    deadline: str
    finished_at: str | None = None
    plan: WorkPlan | None = None
    route: RouteResolveResponse | None = None
    task_id: str
    title: str | None = None
    prompt: str
    status: TaskStatusEnum
    trace_id: str
    created_at: str
    updated_at: str
    created_by: str
    result: InvestigationResult | None = None
    approvals: list[str] | None = None


class PolicyRequest(BaseModel):
    principal_id: str | None = Field(None, pattern=r"^[a-zA-Z0-9._-]{1,80}$")
    action: str = Field(pattern=r"^[a-z_.]{1,80}$")
    resource_id: str = Field(pattern=r"^[a-zA-Z0-9:._-]{1,140}$")
    purpose: str = Field(pattern=r"^[a-z_]{1,80}$")


class PolicyDecisionResponse(BaseModel):
    decision_id: str
    decision: PolicyDecisionEnum
    reason_code: str
    policy_id: str
    evaluated_at: str


class ApprovalDecisionRequest(BaseModel):
    decision: ApprovalDecisionEnum
    reason: str = Field(
        validation_alias=AliasChoices("reason", "rationale"), min_length=8, max_length=500
    )


class ApprovalResponse(BaseModel):
    tenant_id: str
    project: str
    department: str
    trace_id: str
    title: str
    owner_name: str
    asset_id: str | None = None
    is_simulated: bool
    risk: str
    policy_id: str
    reason_code: str
    decision_id: str
    package_hash: str
    created_at: str
    expires_at: str
    can_decide: bool
    approval_blocker: str | None = Field(
        None,
        description="Reason approval is unavailable on a reviewable draft. Rejection is still possible.",
    )
    redacted: bool
    work_package: WorkPackage | None = None
    evidence: list[EvidenceItem] | None = None
    verification: VerificationResult | None = None
    approval_id: str
    task_id: str
    action: str
    requested_by: str
    status: str
    decision: str | None = None
    reason: str | None = None
    decided_by: str | None = None
    decided_at: str | None = None


class RoutePreviewRequest(BaseModel):
    intent: str = Field(min_length=3, max_length=4000)
    required_capabilities: list[str] | None = None


class GraphSummaryResponse(BaseModel):
    node_count: int
    edge_count: int
    node_types: dict[str, int]
    version: int
    tenant_id: str


class SandboxRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: str = Field(min_length=1, max_length=12)
    source: str = Field(min_length=1, max_length=65536)
    source_filename: str | None = None
    artifact_filename: str | None = None
    flags: list[str] | None = Field(None, max_length=12)
    tests: list[dict[str, str]] = Field(default_factory=list, max_length=10)
    task_id: str = Field(pattern=r"^tsk_[a-f0-9]{16}$")


class SandboxRunResponse(BaseModel):
    status: str
    build: dict[str, Any] | None = None
    tests: list[dict[str, Any]] = Field(default_factory=list)
    content_hash: str
    execution_time_ms: int
