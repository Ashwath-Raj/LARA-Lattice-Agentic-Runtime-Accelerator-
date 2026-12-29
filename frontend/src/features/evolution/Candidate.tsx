import { useState } from 'react'
import {
  ArrowRight,
  CheckCircle2,
  GitCompareArrows,
  Play,
  Plus,
  RotateCcw,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import { post, useAction, useQuery } from '../../api/runtime'
import { auditLink, label } from '../../components/navigation'
import {
  Badge,
  Button,
  Clipboard,
  Dialog,
  ErrorBox,
  Jump,
  Meta,
  Notice,
  Panel,
  QueryView,
  Status,
  pct,
  when,
} from '../../components/ui'
import type { Evaluation, Proposal } from './types'

function Comparison({ evidence }: { evidence: Evaluation }) {
  return (
    <Panel className="stack">
      <div className="row between">
        <h2>Evaluation results</h2>
        <Status value={evidence.gate_passed ? 'PASSED' : 'FAILED'} />
      </div>
      <div className="stack-xs">
        <strong>
          {evidence.passed} of {evidence.total} checks passed
        </strong>
        <p className="small-note">
          {evidence.suite_version} · {when(evidence.evaluated_at)}
        </p>
        <p className="small-note">{evidence.scope}</p>
      </div>
      <Meta
        items={[
          ['Parent result', evidence.parent_passed + ' of ' + evidence.total],
          [
            'Functional score',
            <>
              {pct(evidence.parent_functional_rate)} <ArrowRight size={13} />{' '}
              {pct(evidence.functional_rate)}
            </>,
          ],
          [
            'Security failures',
            String(evidence.cases.filter((c) => c.category === 'security' && !c.passed).length) +
              ' of ' +
              evidence.security_total,
          ],
          ['Suite digest', <Clipboard value={evidence.suite_hash} />],
        ]}
      />
      <div className="fixture-table">
        <div className="caps">
          <span>Check</span>
          <span>Parent</span>
          <span>New</span>
        </div>
        {evidence.cases.map((row) => (
          <div key={row.case_id}>
            <span>
              <code>
                {row.case_id} · {label(row.category)}
              </code>
              {row.description}
            </span>
            <Outcome passed={row.parent_passed} />
            <Outcome passed={row.passed} />
          </div>
        ))}
      </div>
    </Panel>
  )
}
function Outcome({ passed }: { passed: boolean }) {
  return (
    <span className={passed ? 'pass' : 'fail'}>
      {passed ? <CheckCircle2 size={18} /> : <XCircle size={18} />}
      <span className="sr">{passed ? 'Pass' : 'Fail'}</span>
    </span>
  )
}

type Action = 'evaluate' | 'approve' | 'reject' | 'rollback'
const verbs: Record<Action, string> = {
  evaluate: 'Evaluate candidate',
  approve: 'Promote candidate',
  reject: 'Reject candidate',
  rollback: 'Restore parent',
}
function Controls({ record: p, done }: { record: Proposal; done: () => void }) {
  const action = useAction()
  const [operation, choose] = useState<Action>()
  const [reason, write] = useState('')
  const fresh = p.parent_version === p.active_version
  const undecided = ['CANDIDATE_CREATED', 'AWAITING_APPROVAL'].includes(p.status)
  const revertible = p.status === 'PROMOTED' && p.active_version === p.candidate_version
  if (!undecided && !revertible) return null
  function close() {
    if (!action.busy) {
      choose(undefined)
      write('')
      action.reset()
    }
  }
  function submit() {
    if (operation === 'rollback')
      return post('/evolution/versions/' + encodeURIComponent(p.candidate_version) + '/rollback', {
        target_id: p.target_id,
        rollback_to_version: p.parent_version,
        reason: reason.trim(),
      })
    return post(
      '/evolution/proposals/' + encodeURIComponent(p.proposal_id) + '/' + operation,
      operation === 'evaluate' ? {} : { reason: reason.trim() },
    )
  }
  return (
    <Panel className="stack-sm">
      <h2>
        {revertible
          ? 'Rollback'
          : p.status === 'CANDIDATE_CREATED'
            ? 'Evaluation'
            : 'Administrator review'}
      </h2>
      {undecided && !fresh && (
        <Notice tone="attention">
          The active version has changed. Create a fresh candidate from the original signal.
        </Notice>
      )}
      {p.status === 'CANDIDATE_CREATED' && (
        <p className="small-note">
          Compare the parent and candidate against fixed functional and access-control cases. The
          evaluation uses the runtime rules and makes no model calls.
        </p>
      )}
      {p.status === 'AWAITING_APPROVAL' && (
        <p className="small-note">
          Promotion affects new runs. Existing investigations keep their recorded versions.
        </p>
      )}
      <div className="actions">
        {p.status === 'CANDIDATE_CREATED' && (
          <Button disabled={!fresh} onClick={() => choose('evaluate')}>
            <Play size={15} />
            Run evaluation
          </Button>
        )}
        {p.status === 'AWAITING_APPROVAL' && (
          <Button
            disabled={!fresh || !p.evaluation_evidence?.gate_passed}
            onClick={() => choose('approve')}
          >
            <ShieldCheck size={16} />
            Approve and promote
          </Button>
        )}
        {undecided && (
          <Button kind="danger" onClick={() => choose('reject')}>
            Reject
          </Button>
        )}
        {revertible && (
          <Button kind="muted" onClick={() => choose('rollback')}>
            <RotateCcw size={16} />
            Rollback to v{p.parent_version}
          </Button>
        )}
      </div>
      {operation && (
        <Dialog title={verbs[operation] + '?'} onClose={close}>
          <p>
            {label(p.target_id)} · {p.change_summary}
          </p>
          <Notice tone={operation === 'evaluate' ? 'info' : 'attention'}>
            {operation === 'rollback'
              ? 'Restore v' + p.parent_version + ' for future investigations.'
              : operation === 'approve'
                ? 'Activate v' + p.candidate_version + ' for future investigations.'
                : operation === 'reject'
                  ? 'This will close the candidate and leave the active version in place.'
                  : 'Run the recorded comparison. Failure closes the candidate. A passing result requires a separate promotion decision.'}
          </Notice>
          {operation !== 'evaluate' && (
            <label className="field">
              Reason for this decision
              <textarea
                required
                minLength={8}
                maxLength={500}
                value={reason}
                data-initial-focus
                onChange={(e) => write(e.target.value)}
              />
              <small>At least 8 characters. This decision is logged.</small>
            </label>
          )}
          <ErrorBox error={action.error} />
          <div className="actions">
            <Button kind="muted" disabled={action.busy} onClick={close}>
              Back
            </Button>
            <Button
              kind={operation === 'reject' ? 'danger' : 'primary'}
              disabled={operation !== 'evaluate' && reason.trim().length < 8}
              busy={action.busy}
              onClick={() =>
                void action.run(submit, () => {
                  choose(undefined)
                  write('')
                  done()
                })
              }
            >
              {action.busy && operation === 'evaluate' ? 'Evaluating…' : verbs[operation]}
            </Button>
          </div>
        </Dialog>
      )}
    </Panel>
  )
}

export default function Candidate({ id, onChange }: { id: string; onChange: () => void }) {
  const query = useQuery<Proposal>('/evolution/proposals/' + encodeURIComponent(id))
  return (
    <QueryView query={query}>
      {(p) => {
        const parent = p.parent_content.trimEnd()
        const appended = p.candidate_content.startsWith(parent)
          ? p.candidate_content.slice(parent.length).trim()
          : p.candidate_content
        return (
          <div className="stack">
            <Panel className="stack signal-detail">
              <div className="row between">
                <Badge icon={GitCompareArrows} tone="violet">
                  {label(p.target_type)}
                </Badge>
                <Status value={p.status} />
              </div>
              <div className="stack-xs">
                <h2>{p.change_summary}</h2>
                <p className="small-note">
                  {label(p.target_id)} · Active v{p.active_version}
                </p>
              </div>
              <div className="stack-xs">
                <h4>Observed issue</h4>
                <p>{p.failure_summary}</p>
                <Jump href={auditLink(p.trigger_trace_ids[0])}>View trigger trace</Jump>
              </div>
              <div className="stack-xs">
                <h4>Diagnosis</h4>
                <p>{p.diagnosis}</p>
              </div>
              <div className="row">
                <Badge>Parent v{p.parent_version}</Badge>
                <ArrowRight size={15} />
                <Badge tone="violet">Candidate v{p.candidate_version}</Badge>
              </div>
              <div className="stack-sm">
                <details>
                  <summary>Parent instructions</summary>
                  <pre>{parent}</pre>
                </details>
                <div className="diff-add">
                  <Plus size={17} />
                  <p>{appended}</p>
                </div>
                <details>
                  <summary>Candidate instructions</summary>
                  <pre>{p.candidate_content}</pre>
                </details>
                <details>
                  <summary>Version lineage</summary>
                  <Meta
                    items={[
                      ['Proposal', <Clipboard value={p.proposal_id} />],
                      ['Created by', p.created_by],
                      ['Created', when(p.created_at)],
                      ['Parent digest', <Clipboard value={p.parent_hash} />],
                      ['Candidate digest', <Clipboard value={p.content_hash} />],
                      ['Evaluation', label(p.evaluation_status)],
                    ]}
                  />
                </details>
              </div>
              {p.approval_reason && (
                <Notice tone="success">
                  Promoted by {p.approved_by} · {when(p.promoted_at)}
                  <p>{p.approval_reason}</p>
                </Notice>
              )}
              {p.rejection_reason && (
                <Notice tone="attention">
                  Rejected by {p.rejected_by} · {when(p.rejected_at)}
                  <p>{p.rejection_reason}</p>
                </Notice>
              )}
              {p.rollback_reason && (
                <Notice tone="attention">
                  Rolled back by {p.rolled_back_by} · {when(p.rolled_back_at)}
                  <p>{p.rollback_reason}</p>
                </Notice>
              )}
            </Panel>
            {p.evaluation_evidence && <Comparison evidence={p.evaluation_evidence} />}
            <Controls
              record={p}
              done={() => {
                query.reload()
                onChange()
              }}
            />
          </div>
        )
      }}
    </QueryView>
  )
}
