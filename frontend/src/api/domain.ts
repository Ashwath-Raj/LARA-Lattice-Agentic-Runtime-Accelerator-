export interface Identity {
  principal_id: string
  disabled?: boolean
  tenant_id: string
  display_name: string
  roles: string[]
  synthetic: boolean
  attributes: { department: string; project: string; clearance: string; employment_status: string }
}

export interface Runtime {
  status: string
  version: string
  demo: boolean
  repository: string
  storage: string
  graph_version: number | null
  sandbox: string
  maintenance: string
  max_upload_bytes: number
  model: { provider: string; model: string; status: string; max_classification: string }
}

export type Purpose = 'incident_investigation' | 'inspection_maintenance'
export interface SourceRecord {
  incident_id: string | null
  asset_id: string
  inspection_id: string | null
  site: string
  reported_at: string
}
export type Catalogue = Partial<Record<Purpose, SourceRecord[]>>
export interface Plan {
  workflow_id: string
  version: string
  objective: string
  subtasks: { agent_id: string; purpose: string; depends_on: string[] }[]
  required_capabilities: string[]
  optional_capabilities: string[]
  proposed_actions: string[]
  blocked_action: boolean
}
export interface HighwayNode {
  node_id: string
  label: string
  type: string
  classification: string
  capabilities: string[]
  revision: string | null
  effective_date: string | null
  trust_score: number
  selected: boolean
  decision_id: string
  policy_id: string
}
export interface HighwayEdge {
  edge_id: string
  source: string
  target: string
  edge_type: string
  weight: number
  selected: boolean
}
export interface PathScore {
  capability: string
  path: string[]
  edge_ids: string[]
  score_components: Record<string, number>
  score: number
}
export interface Highway {
  route_id: string
  task_id: string
  principal_id: string
  graph_version: number
  resolved_at: string
  purpose: Purpose
  intent: string
  required_capabilities: string[]
  missing_capabilities: string[]
  status: string
  selected_path: string[]
  selected_paths: PathScore[]
  alternatives: PathScore[]
  excluded_candidates: { node_id?: string; reason_code: string; revision?: string; count?: number }[]
  permitted_tools: string[]
  permitted_agents: string[]
  permitted_sources: string[]
  score_components: Record<string, number>
  weights: Record<string, number>
  score: number
  nodes: HighwayNode[]
  edges: HighwayEdge[]
}
export interface Evidence {
  evidence_id: string
  source_id: string
  source_title: string
  source_revision: string
  classification: string
  content: string
  location: string
  relevance_score: number
  retrieved_at: string
  provenance: {
    record_id: string
    timestamp?: string
    sha256: string
    synthetic: boolean
    route_id: string
  }
  context_only: boolean
}
export interface Observation {
  metric: string
  value: number
  unit: string
  threshold: number
  observed_at: string
  above_threshold: boolean
  delta: number
}
export interface Procedure {
  document_id: string
  revision: string
  status: string
  effective_date: string
}
export interface Delegation {
  agent_id: string
  delegation_id: string
  parent_delegation_id: string
  originating_principal_id: string
  allowed_sources: string[]
  allowed_tools: string[]
  evidence_ids: string[]
  max_risk_level: string
  expires_at: string
  agent_version: string
  objective: string
  content_hash: string
}
interface Specialist {
  agent: string
  mode: string
  version: string
}
export interface Research extends Specialist {
  evidence_ids: string[]
  unresolved_questions: string[]
}
export interface Analysis extends Specialist {
  recommendation: string
  hypotheses: string[]
  observation_notes?: string[]
  uncertainty: string
  facts: { claim: string; evidence_id: string }[]
  evidence_ids: string[]
}
export interface Verification extends Specialist {
  verdict: string
  unsupported_claims: string[]
  sop_reference: string | null
  verification_status: string
  checks: { label: string; passed: boolean }[]
}
export interface WorkPackage {
  title: string
  asset_id: string
  incident_id?: string
  inspection_id?: string
  procedure?: Procedure | null
  observations: Observation[]
  recommendation: string
  uncertainty: string
  action: string
  verification_status: string
  evidence_ids: string[]
  prepared_at: string
}
export interface Result {
  retrieved_evidence?: Evidence[]
  observations?: Observation[]
  procedure?: Procedure | null
  issues?: string[]
  action_status?: string
  provider?: string
  model?: string
  delegations?: Delegation[]
  research?: Research
  analysis?: Analysis
  verification?: Verification
  work_package?: WorkPackage | null
  approval_id?: string
  simulated_maintenance_execution?: { approved_by: string; approval_id: string; [key: string]: unknown }
}
export interface Attachment {
  file_id: string
  filename: string
  size_bytes: number
  content_type: string
}
export interface Accepted {
  task_id: string
  status: string
  trace_id: string
  created_at: string
}
export interface Task extends Accepted {
  purpose: Purpose
  tenant_id: string
  owner_name: string
  department: string
  project: string
  created_by: string
  title: string
  prompt: string
  updated_at: string
  deadline: string
  finished_at: string | null
  synthetic: boolean
  attempt: number
  classification: string
  active_agent: string | null
  agent_versions: Record<string, string>
  request_maintenance: boolean
  request_id: string
  asset_id: string | null
  incident_id: string | null
  inspection_id: string | null
  redacted: boolean
  attachments: Attachment[]
  error: { code: string; message: string } | null
  plan: Plan | null
  result: Result | null
  route: Highway | null
  previous_task_id: string | null
  memory_id: string | null
  approvals: string[] | null
}
export interface Approval {
  approval_id: string
  task_id: string
  trace_id: string
  title: string
  asset_id: string
  owner_name: string
  requested_by: string
  action: string
  risk: string
  status: string
  can_decide: boolean
  approval_blocker?: string
  created_at: string
  expires_at: string
  policy_id: string
  reason_code: string
  decision_id: string
  package_hash: string
  decided_by?: string
  decided_at?: string
  decision?: string
  reason?: string
  redacted: boolean
  work_package?: WorkPackage
  verification?: Verification
  evidence?: Evidence[]
}
export interface AuditEvent {
  event_id: string
  timestamp: string
  event_type: string
  task_id?: string
  principal_id: string
  trace_id: string
  request_id: string
  resource_id?: string
  policy_decision?: string
  action?: string
  reason_code?: string
  details: Record<string, unknown>
}
export interface Agent {
  agent_id: string
  name: string
  role: string
  description: string
  current_version: string
  parent_version: string | null
  content_hash: string
  skills: string[]
  capabilities: string[]
  status: string
}
