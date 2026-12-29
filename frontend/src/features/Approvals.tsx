import { useState } from 'react'
import {
  CheckCircle2,
  CircleCheckBig,
  ClipboardCheck,
  FileClock,
  Fingerprint,
  RefreshCw,
  XCircle,
} from 'lucide-react'
import type { Approval } from '../api/domain'
import { post, useAction, useQuery } from '../api/runtime'
import { useWorkspace } from '../components/layout/AppShell'
import {
  Badge,
  Button,
  Clipboard,
  Dialog,
  Empty,
  ErrorBox,
  Jump,
  Meta,
  Notice,
  PageTitle,
  Panel,
  QueryView,
  Segments,
  Status,
  when,
} from '../components/ui'
import { Link, approvalLink, auditLink, go, label, taskLink } from '../components/navigation'
import { useAuth } from './auth/AuthContext'
import { Checks, Findings, Ledger, ReadingGrid } from './Evidence'
import './approvals.css'

type Verdict = 'APPROVE' | 'REJECT'
function Decision({ record, done }: { record: Approval; done: () => void }) {
  const [reason, write] = useState('')
  const [confirm, choose] = useState<Verdict>()
  const action = useAction()
  const approve = confirm === 'APPROVE'
  const request = () =>
    post<Approval>('/approvals/' + record.approval_id + '/decision', {
      decision: confirm,
      reason: reason.trim(),
    })
  return (
    <div className="decision-box stack-sm">
      <h3>Supervisor decision</h3>
      {record.approval_blocker && (
        <Notice tone="policy">
          <strong>Approval unavailable</strong>
          <p>{record.approval_blocker}</p>
          <p>You can reject this draft and explain what needs to change.</p>
        </Notice>
      )}
      <label className="field">
        Reason for your decision
        <textarea
          value={reason}
          minLength={8}
          maxLength={500}
          onChange={(e) => write(e.target.value)}
          placeholder="Explain what in the evidence supports your decision."
          required
        />
        <small>At least 8 characters. This reason becomes part of the audit record.</small>
      </label>
      <div className="actions">
        {!record.approval_blocker && (
          <Button disabled={reason.trim().length < 8} onClick={() => choose('APPROVE')}>
            <CheckCircle2 size={17} />
            Approve simulation
          </Button>
        )}
        <Button kind="danger" disabled={reason.trim().length < 8} onClick={() => choose('REJECT')}>
          <XCircle size={17} />
          Reject
        </Button>
      </div>
      {confirm && (!approve || !record.approval_blocker) && (
        <Dialog
          title={approve ? 'Approve simulated submission?' : 'Reject this draft?'}
          onClose={() => {
            if (!action.busy) {
              choose(undefined)
              action.reset()
            }
          }}
        >
          <div className="stack-xs">
            <h3>{record.title}</h3>
            <p className="small-note">
              {record.asset_id} · Requested by {record.owner_name}
            </p>
          </div>
          <Notice tone={approve ? 'attention' : 'neutral'}>
            {approve
              ? 'LARA will create one simulated maintenance receipt. No external system or equipment will be changed.'
              : 'LARA will close the case without creating a maintenance receipt.'}
          </Notice>
          <p>{reason.trim()}</p>
          <ErrorBox error={action.error} />
          <div className="actions">
            <Button
              kind="muted"
              disabled={action.busy}
              onClick={() => {
                choose(undefined)
                action.reset()
              }}
            >
              Back
            </Button>
            <Button
              kind={approve ? 'primary' : 'danger'}
              busy={action.busy}
              onClick={() =>
                void action.run(request, () => {
                  choose(undefined)
                  done()
                })
              }
            >
              {approve ? 'Confirm approval' : 'Confirm rejection'}
            </Button>
          </div>
        </Dialog>
      )}
    </div>
  )
}
function Review({ id }: { id: string }) {
  const { user } = useAuth()
  const { refresh, switchAccount } = useWorkspace()
  const detail = useQuery<Approval>('/approvals/' + encodeURIComponent(id), {
    poll: (row) => (row.status === 'PENDING' ? 18000 : 0),
  })
  return (
    <QueryView query={detail}>
      {(row) => {
        const report = row.work_package
        const pending = row.status === 'PENDING'
        return (
          <Panel className="stack approval-report" id="review-detail">
            <div className="row between">
              <Badge icon={ClipboardCheck} tone="attention">
                Simulated maintenance
              </Badge>
              <Status value={row.status} />
            </div>
            <div className="stack-xs">
              <h2>{row.title}</h2>
              <p className="small-note">
                {[row.asset_id, 'Requested by ' + row.owner_name, when(row.created_at)]
                  .filter(Boolean)
                  .join(' · ')}
              </p>
            </div>
            {pending && (
              <Notice tone={row.can_decide ? 'attention' : 'policy'}>
                {row.can_decide
                  ? 'Check the readings, evidence and verification before deciding.'
                  : row.requested_by === user.principal_id
                    ? 'You submitted this request. A different supervisor must decide it.'
                    : 'Only an authorised supervisor in this work scope can decide this request.'}
                <span className="block">Expires {when(row.expires_at)}.</span>
                {user.synthetic && !row.can_decide && (
                  <button type="button" className="jump switch-review" onClick={switchAccount}>
                    <Fingerprint size={16} />
                    Switch identity
                  </button>
                )}
              </Notice>
            )}
            {row.decision && (
              <Notice tone={row.decision === 'APPROVE' ? 'success' : 'neutral'}>
                <strong>
                  {row.decision === 'APPROVE' ? 'Simulation approved' : 'Request rejected'}
                </strong>{' '}
                by {row.decided_by} · {when(row.decided_at)}
                {row.reason && <p>{row.reason}</p>}
              </Notice>
            )}
            {row.redacted ? (
              <Notice tone="policy">
                Your access covers review metadata. The work package and source content are restricted.
              </Notice>
            ) : (
              report && (
                <>
                  <ReadingGrid rows={report.observations} />
                  <Findings report={report} />
                  {row.verification && (
                    <>
                      <hr />
                      <Checks review={row.verification} />
                    </>
                  )}
                  <hr />
                  <div>
                    <h3>Supporting evidence ({row.evidence?.length || 0})</h3>
                    <Ledger items={row.evidence || []} />
                  </div>
                </>
              )
            )}
            <details className="policy-record">
              <summary>Decision policy and package integrity</summary>
              <Meta
                items={[
                  ['Policy', row.policy_id],
                  ['Rule', label(row.reason_code)],
                  ['Action', <code>{row.action}</code>],
                  ['Risk', label(row.risk)],
                  ['Request decision', <Clipboard value={row.decision_id} />],
                  ['Approval ID', <Clipboard value={row.approval_id} />],
                  ['Package digest', <Clipboard value={row.package_hash} />],
                ]}
              />
            </details>
            {row.can_decide && pending && (
              <Decision
                key={row.package_hash + (row.approval_blocker || '')}
                record={row}
                done={() => {
                  detail.reload()
                  refresh()
                  go(approvalLink(row.approval_id), true)
                }}
              />
            )}
            <div className="row between">
              <Jump href={taskLink(row.task_id)}>Open investigation</Jump>
              <Jump href={auditLink(row.trace_id)}>View trace</Jump>
            </div>
          </Panel>
        )
      }}
    </QueryView>
  )
}

export default function Approvals({ params }: { params: URLSearchParams }) {
  const { approvals } = useWorkspace()
  const selected = params.get('id')
  const rows = approvals.data || []
  const pending = rows.filter((row) => row.status === 'PENDING')
  const initial = selected
    ? rows.find((row) => row.approval_id === selected)?.status !== 'PENDING'
    : !pending.length
  const filter = params.get('show') || (initial ? 'all' : 'pending')
  const list = filter === 'pending' ? pending : rows
  const id = selected || list[0]?.approval_id
  return (
    <>
      <PageTitle
        title="Approvals"
        description="Review verified drafts before a simulated maintenance submission."
        actions={
          <Button kind="muted" onClick={approvals.reload}>
            <RefreshCw size={16} />
            Refresh queue
          </Button>
        }
      />
      <QueryView query={approvals}>
        {() => (
          <div className="approval-layout">
            <Panel className="approval-list">
              <Segments<'pending' | 'all'>
                name="Approval queue"
                items={[
                  ['pending', 'Pending (' + pending.length + ')'],
                  ['all', 'All (' + rows.length + ')'],
                ]}
                value={filter === 'all' ? 'all' : 'pending'}
                onChange={(show) => go('/app/approvals?show=' + show)}
              />
              {list.length ? (
                <div className="approval-items">
                  {list.map((item) => (
                    <Link
                      href={approvalLink(item.approval_id) + '&show=' + filter}
                      key={item.approval_id}
                      aria-current={item.approval_id === id ? 'true' : undefined}
                    >
                      <div className="row between">
                        <Status value={item.status} />
                        {item.can_decide && <span className="review-ready">Your review</span>}
                      </div>
                      <strong>{item.title}</strong>
                      <small>{[item.asset_id, item.owner_name].filter(Boolean).join(' · ')}</small>
                      <time dateTime={item.created_at}>{when(item.created_at)}</time>
                    </Link>
                  ))}
                </div>
              ) : (
                <Empty icon={FileClock} title={filter === 'all' ? 'No requests' : 'Queue clear'} />
              )}
            </Panel>
            {id ? (
              <Review key={id} id={id} />
            ) : (
              <Panel>
                <Empty
                  icon={CircleCheckBig}
                  title="No reviews to show"
                  action={<Jump href="/app/tasks">View investigations</Jump>}
                >
                  Verified maintenance drafts appear here when an operational user requests approval.
                </Empty>
              </Panel>
            )}
          </div>
        )}
      </QueryView>
    </>
  )
}
