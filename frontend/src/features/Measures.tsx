import { ArrowLeft, ArrowRight, ChartNoAxesCombined, RefreshCw } from 'lucide-react'
import { useQuery } from '../api/runtime'
import { Button, Badge, Empty, Jump, PageTitle, Panel, QueryView, Status, when } from '../components/ui'
import { Link, go, auditLink, taskLink, label } from '../components/navigation'
import './measures.css'

interface Timing {
  samples: number
  median_ms: number | null
}
interface Attempt {
  task_id: string
  trace_id: string
  created_at: string
  status: string
  attempt: number
  purpose: string
  synthetic: boolean
  evidence_ms: number | null
  package_ms: number | null
  review_ms: number | null
  inference_ms: number | null
  input_tokens: number
  output_tokens: number
  reported_usage_count: number
  model_completions: number
  corrections: number
  feedback: number
  policy_blocked: boolean
}
interface Measures {
  as_of: string
  days: number
  attempts: number
  synthetic_attempts: number
  evidence: Timing
  package: Timing
  review: Timing
  corrections: number
  feedback: number
  policy_blocked_attempts: number
  model_requests: number
  model_completions: number
  reported_usage_count: number
  input_tokens: number
  output_tokens: number
  rows: Attempt[]
}

function duration(ms: number | null) {
  if (ms === null) return '—'
  if (ms < 1000) return Math.round(ms) + ' ms'
  if (ms < 60000) return (Math.round(ms / 10) / 100).toFixed(2) + ' s'
  if (ms < 3600000) return (ms / 60000).toFixed(1) + ' min'
  return (ms / 3600000).toFixed(1) + ' h'
}

export function CaseMeasures({ taskId }: { taskId: string }) {
  const data = useQuery<Measures>('/audit/measures?task_id=' + encodeURIComponent(taskId))
  return (
    <QueryView query={data}>
      {({ rows: [row] }) =>
        row ? (
          <Panel
            title="Time to each milestone"
            action={<Jump href="/app/audit?view=measures">Pilot measures</Jump>}
          >
            <dl className="durations case-time">
              <div>
                <dt>Evidence ready</dt>
                <dd>{duration(row.evidence_ms)}</dd>
              </div>
              <div>
                <dt>Package ready</dt>
                <dd>{duration(row.package_ms)}</dd>
              </div>
              <div>
                <dt>Supervisor review</dt>
                <dd>{duration(row.review_ms)}</dd>
              </div>
            </dl>
            <p className="small-note">
              Evidence and package times include the queue. Review time starts at the approval request. A
              dash means the milestone hasn’t been recorded.
            </p>
            {row.inference_ms !== null && (
              <div className="model-line">
                <strong>{duration(row.inference_ms)} in completed model calls</strong>
                {row.reported_usage_count > 0 && (
                  <span>
                    {row.input_tokens.toLocaleString()} input · {row.output_tokens.toLocaleString()}{' '}
                    output tokens{row.reported_usage_count < row.model_completions ? ' (partial)' : ''}
                  </span>
                )}
              </div>
            )}
          </Panel>
        ) : null
      }
    </QueryView>
  )
}

function Sample({ title, timing, total }: { title: string; timing: Timing; total: number }) {
  return (
    <div>
      <dt>{title}</dt>
      <dd>{duration(timing.median_ms)}</dd>
      <span className="sample-track" aria-hidden>
        <i style={{ width: (100 * timing.samples) / total + '%' }} />
      </span>
      <small>
        {timing.samples} of {total} attempts
      </small>
    </div>
  )
}

function Summary({ report: r }: { report: Measures }) {
  const synthetic = r.synthetic_attempts === r.attempts
  return (
    <>
      <Panel
        className="measure-summary"
        title="Median time"
        action={
          <Badge tone="info">
            {synthetic
              ? 'Synthetic workspace'
              : r.synthetic_attempts
                ? r.synthetic_attempts + ' synthetic attempts'
                : 'Operational workspace'}
          </Badge>
        }
      >
        <dl className="durations">
          <Sample title="Evidence assembled" timing={r.evidence} total={r.attempts} />
          <Sample title="Work package prepared" timing={r.package} total={r.attempts} />
          <Sample title="Supervisor decision" timing={r.review} total={r.attempts} />
        </dl>
        <p className="small-note">
          Bars show the share of attempts that reached each milestone. Evidence and package times start
          at submission. Decision timing starts when review is requested.
        </p>
      </Panel>
      <div className="split">
        <Panel title="Review and policy">
          <dl className="metric-rows">
            <div>
              <dt>Feedback received</dt>
              <dd>{r.feedback}</dd>
            </div>
            <div>
              <dt>Marked as corrections</dt>
              <dd>{r.corrections}</dd>
            </div>
            <div>
              <dt>Attempts with a policy block</dt>
              <dd>
                {r.policy_blocked_attempts} of {r.attempts}
              </dd>
            </div>
          </dl>
          <p className="small-note">
            A blocked action counts once per attempt. Routine approval requests and restricted sources
            omitted from a route don’t count as blocks.
          </p>
        </Panel>
        <Panel title="Model usage">
          <dl className="metric-rows">
            <div>
              <dt>Completed calls</dt>
              <dd>
                {r.model_completions} of {r.model_requests}
              </dd>
            </div>
            <div>
              <dt>Input tokens</dt>
              <dd>{r.reported_usage_count ? r.input_tokens.toLocaleString() : '—'}</dd>
            </div>
            <div>
              <dt>Output tokens</dt>
              <dd>{r.reported_usage_count ? r.output_tokens.toLocaleString() : '—'}</dd>
            </div>
          </dl>
          <p className="small-note">
            {r.model_requests
              ? 'Token counts cover ' +
                r.reported_usage_count +
                ' of ' +
                r.model_requests +
                ' requests with a complete usage report.'
              : 'No model requests were recorded for this period.'}
          </p>
        </Panel>
      </div>
    </>
  )
}

function AttemptRow({ row }: { row: Attempt }) {
  return (
    <li className="measure-row">
      <div>
        <Link className="jump" href={taskLink(row.task_id)}>
          Attempt {row.attempt}
          <ArrowRight size={14} />
        </Link>
        <small>
          {label(row.purpose)} · {when(row.created_at)}
        </small>
      </div>
      <Status value={row.status} />
      <dl>
        <div>
          <dt>Evidence</dt>
          <dd>{duration(row.evidence_ms)}</dd>
        </div>
        <div>
          <dt>Package</dt>
          <dd>{duration(row.package_ms)}</dd>
        </div>
        <div>
          <dt>Corrections</dt>
          <dd>{row.corrections}</dd>
        </div>
      </dl>
      <Jump href={auditLink(row.trace_id)}>Trace</Jump>
    </li>
  )
}
const pageSize = 20
export default function MeasuresView({ params }: { params: URLSearchParams }) {
  const days = ['7', '30', '90', '365'].includes(params.get('days') || '') ? params.get('days')! : '30'
  const purpose = ['incident_investigation', 'inspection_maintenance'].includes(
    params.get('purpose') || '',
  )
    ? params.get('purpose')!
    : ''
  const page = Math.min(100000, Math.max(1, parseInt(params.get('page') || '1') || 1))
  const query = new URLSearchParams({
    days,
    offset: String((page - 1) * pageSize),
    limit: String(pageSize),
  })
  if (purpose) query.set('purpose', purpose)
  const data = useQuery<Measures>('/audit/measures?' + query)
  function change(values: Record<string, string>) {
    const next = new URLSearchParams({ view: 'measures', days, purpose, ...values })
    if (!next.get('purpose')) next.delete('purpose')
    go('/app/audit?' + next)
  }
  return (
    <>
      <PageTitle
        title="Pilot measures"
        back={
          <Link className="jump back" href="/app/audit">
            <ArrowLeft size={16} />
            Audit Trail
          </Link>
        }
        description="Each visible investigation attempt contributes its own recorded milestones."
        actions={
          <Button kind="muted" onClick={data.reload}>
            <RefreshCw size={16} />
            Refresh
          </Button>
        }
      />
      <div className="stack">
        <div className="measure-filter row">
          <label>
            <span className="sr">Period</span>
            <select value={days} onChange={(e) => change({ days: e.target.value })}>
              {[7, 30, 90, 365].map((n) => (
                <option value={n} key={n}>
                  Last {n} days
                </option>
              ))}
            </select>
          </label>
          <label>
            <span className="sr">Workflow</span>
            <select value={purpose} onChange={(e) => change({ purpose: e.target.value })}>
              <option value="">All workflows</option>
              <option value="incident_investigation">Incident investigation</option>
              <option value="inspection_maintenance">Inspection to maintenance</option>
            </select>
          </label>
          {data.data && <span className="small-note">As of {when(data.data.as_of)}</span>}
        </div>
        <QueryView query={data}>
          {(r) =>
            r.attempts ? (
              <>
                <Summary report={r} />
                <Panel title="Recorded attempts" action={<Badge>{r.attempts} total</Badge>}>
                  <ul className="measure-list">
                    {r.rows.map((row) => (
                      <AttemptRow key={row.task_id} row={row} />
                    ))}
                  </ul>
                  {(r.attempts > pageSize || page > 1) && (
                    <div className="row between pagination">
                      <Button
                        kind="muted"
                        disabled={page <= 1}
                        onClick={() => change({ page: String(page - 1) })}
                      >
                        Newer
                      </Button>
                      <span>Page {page}</span>
                      <Button
                        kind="muted"
                        disabled={page * pageSize >= r.attempts}
                        onClick={() => change({ page: String(page + 1) })}
                      >
                        Older
                      </Button>
                    </div>
                  )}
                </Panel>
              </>
            ) : (
              <Panel>
                <Empty title="No attempts in this period" icon={ChartNoAxesCombined}>
                  Choose another workflow or expand the time range.
                </Empty>
              </Panel>
            )
          }
        </QueryView>
      </div>
    </>
  )
}
