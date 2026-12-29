export interface Change {
  target_type: string
  name: string
  instruction: string
  diagnosis: string
}
export interface Signal {
  failure_id: string
  agent_id: string
  created_at: string
  trace_id: string
  task_id?: string
  failure_type: string
  observed_output: string
  expected_behaviour?: string
  suggested_strategy: string
  active_controls: Record<string, boolean>
  synthetic: boolean
}
export interface SignalSet {
  signals: Signal[]
  options: Record<string, Change>
}
export interface Evaluation {
  suite_version: string
  suite_hash: string
  total: number
  passed: number
  failed: number
  parent_passed: number
  security_passed: boolean
  security_total: number
  gate_passed: boolean
  functional_rate: number
  parent_functional_rate: number
  evaluated_at: string
  scope: string
  cases: {
    case_id: string
    category: string
    description: string
    parent_passed: boolean
    passed: boolean
  }[]
}
export interface Proposal {
  proposal_id: string
  target_id: string
  target_type: string
  trigger_trace_ids: string[]
  failure_summary: string
  diagnosis: string
  change_summary: string
  parent_version: string
  candidate_version: string
  active_version?: string
  parent_content: string
  candidate_content: string
  parent_hash: string
  content_hash: string
  strategy: string
  status: string
  evaluation_status: string
  evaluation_evidence?: Evaluation
  evaluation_hash?: string
  created_at: string
  created_by: string
  approved_by?: string
  promoted_at?: string
  approval_reason?: string
  rejected_at?: string
  rejected_by?: string
  rejection_reason?: string
  rolled_back_at?: string
  rolled_back_by?: string
  rollback_reason?: string
}
