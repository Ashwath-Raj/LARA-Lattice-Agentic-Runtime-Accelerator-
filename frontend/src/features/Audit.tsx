import { useState } from 'react'
import {
  ChartNoAxesCombined,
  ArrowLeft,
  ArrowRight,
  BookOpenCheck,
  Bot,
  CalendarClock,
  ChevronDown,
  CircleCheckBig,
  Cpu,
  Database,
  FileText,
  Fingerprint,
  FlaskConical,
  ListFilter,
  LockKeyhole,
  Network,
  RefreshCw,
  Search,
  ShieldCheck,
  Wrench,
  type LucideIcon,
} from 'lucide-react'
import type { AuditEvent } from '../api/domain'
import { useQuery } from '../api/runtime'
import { useWorkspace } from '../components/layout/AppShell'
import { auditLink, go, label, Link, taskLink } from '../components/navigation'
import {
  Badge,
  Button,
  Clipboard,
  Empty,
  Jump,
  Meta,
  Notice,
  ObjectDetails,
  PageTitle,
  Panel,
  QueryView,
  Status,
  when,
} from '../components/ui'
import MeasuresView from './Measures'
import './audit.css'

const pageSize = 30
const eventNames = [
  'TASK_CREATED',
  'FOLLOW_UP_CREATED',
  'TASK_PLANNED',
  'TASK_STATE_TRANSITION',
  'HIGHWAY_ROUTE_RESOLVED',
  'HIGHWAY_ROUTE_RECHECKED',
  'ROUTE_PREVIEWED',
  'SOURCE_READ_AUTHORIZED',
  'SOURCE_READ_DENIED',
  'EVIDENCE_ASSEMBLED',
  'AGENT_DELEGATED',
  'MODEL_REQUESTED',
  'MODEL_COMPLETED',
  'AGENT_COMPLETED',
  'VERIFICATION_COMPLETED',
  'TASK_FAILED',
  'WORK_PACKAGE_PREPARED',
  'POLICY_SIMULATED',
  'APPROVAL_REQUESTED',
  'APPROVAL_DECIDED',
  'APPROVAL_DENIED',
  'TOOL_EXECUTED',
  'TOOL_SIMULATED',
  'MEMORY_RELEASED',
  'MEMORY_REVOKED',
  'REVIEWER_FEEDBACK',
  'EVOLUTION_DIAGNOSED',
  'EVOLUTION_EVALUATED',
  'EVOLUTION_PROMOTED',
  'EVOLUTION_ROLLED_BACK',
  'GRAPH_AVAILABILITY_CHANGED',
  'PRINCIPAL_PROVISIONED',
  'PRINCIPAL_DISABLED',
  'SESSION_CREATED',
  'BUNDLE_EXPORTED',
  'EXECUTION_INTERRUPTED',
  'RULES_APPLIED',
  'TASK_CANCELLED',
  'TOOL_DENIED',
  'SANDBOX_EXECUTION_DENIED',
  'APPROVAL_EXPIRED',
]
const categories: Record<string, LucideIcon> = {
  TASK: FileText,
  SOURCE: Database,
  AGENT: Bot,
  MODEL: Cpu,
  POLICY: ShieldCheck,
  APPROVAL: CircleCheckBig,
  TOOL: Wrench,
  EVOLUTION: FlaskConical,
  SESSION: Fingerprint,
  HIGHWAY: Network,
  VERIFICATION: ShieldCheck,
}
const fields = ['task', 'trace', 'principal', 'event', 'since', 'until']
function Filters({ params }: { params: URLSearchParams }) {
  const { tasks } = useWorkspace()
  const [error, notify] = useState('')
  return (
    <form
      className="audit-filters"
      onSubmit={(event) => {
        event.preventDefault()
        const data = new FormData(event.currentTarget)
        const next = new URLSearchParams()
        for (const name of fields) {
          const value = String(data.get(name) || '').trim()
          if (value) next.set(name, name === 'event' ? value.toUpperCase() : value)
        }
        if (next.get('since') && next.get('until') && next.get('since')! > next.get('until')!) {
          notify('Choose an end time on or after the start time.')
          return
        }
        notify('')
        go('/app/audit?' + next.toString())
      }}
    >
      <label className="field">
        Trace ID
        <input
          name="trace"
          placeholder="All traces"
          defaultValue={params.get('trace') || ''}
          maxLength={120}
          spellCheck={false}
        />
      </label>
      <label className="field">
        Investigation ID
        <input
          list="task-ids"
          name="task"
          placeholder="All investigations"
          defaultValue={params.get('task') || ''}
          maxLength={120}
          spellCheck={false}
        />
      </label>
      <datalist id="task-ids">
        {tasks.data?.map((row) => (
          <option value={row.task_id} key={row.task_id}>
            {row.title} · Attempt {row.attempt}
          </option>
        ))}
      </datalist>
      <label className="field">
        Identity ID
        <input
          name="principal"
          placeholder="All visible identities"
          defaultValue={params.get('principal') || ''}
          maxLength={120}
          spellCheck={false}
        />
      </label>
      <label className="field">
        Event type
        <input
          name="event"
          list="event-names"
          placeholder="All events"
          defaultValue={params.get('event') || ''}
          maxLength={120}
          spellCheck={false}
        />
      </label>
      <datalist id="event-names">
        {eventNames.map((name) => (
          <option value={name} key={name}>
            {label(name)}
          </option>
        ))}
      </datalist>
      <label className="field">
        From (local time)
        <input type="datetime-local" name="since" defaultValue={params.get('since') || ''} />
      </label>
      <label className="field">
        Through (local time)
        <input type="datetime-local" name="until" defaultValue={params.get('until') || ''} />
      </label>
      {error && <Notice tone="danger">{error}</Notice>}
      <div className="actions">
        <Button type="submit" className="compact">
          <Search size={16} />
          Apply filters
        </Button>
        <Link
          href="/app/audit"
          className="btn plain"
          onClick={(event) => {
            event.currentTarget.closest('form')?.reset()
            notify('')
          }}
        >
          Clear
        </Link>
      </div>
    </form>
  )
}
function Summary({ event: e }: { event: AuditEvent }) {
  const kind = e.event_type.split('_')[0]
  const Icon = categories[kind] || BookOpenCheck
  const hint = e.details.to_status || e.details.agent_id || e.details.decision || e.details.status
  return (
    <summary>
      <span className={'event-icon kind-' + kind}>
        <Icon size={18} />
      </span>
      <span className="event-title">
        <strong>{label(e.event_type)}</strong>
        <small>
          {e.principal_id || 'System'}
          {typeof hint === 'string' ? ' · ' + label(hint) : ''}
        </small>
      </span>
      {e.policy_decision && <Status value={e.policy_decision} />}
      <time title={e.timestamp} dateTime={e.timestamp}>
        {new Date(e.timestamp).toLocaleDateString(undefined, {
          day: 'numeric',
          month: 'short',
          year: 'numeric',
        })}
        <small>{when(e.timestamp, true)}</small>
      </time>
      <ChevronDown size={16} />
    </summary>
  )
}
function EventRow({ event: e, trace }: { event: AuditEvent; trace: string | null }) {
  return (
    <details className="audit-row">
      <Summary event={e} />
      <div className="event-details">
        <div className="stack-sm">
          <Meta
            items={[
              ['Event', <code>{e.event_type}</code>],
              ['Time (UTC)', <code>{e.timestamp}</code>],
              ['Identity', e.principal_id],
              ['Action', e.action],
              ['Resource', e.resource_id],
              ['Reason', e.reason_code && label(e.reason_code)],
            ]}
          />
          <div className="row">
            {trace !== e.trace_id && e.trace_id && (
              <Jump href={auditLink(e.trace_id)}>View this trace</Jump>
            )}
            {e.task_id && <Jump href={taskLink(e.task_id)}>Open case</Jump>}
            {typeof e.details.next_task_id === 'string' && (
              <Jump href={taskLink(e.details.next_task_id)}>Open next attempt</Jump>
            )}
          </div>
        </div>
        <Meta
          items={[
            ['Event ID', <Clipboard name="event ID" value={e.event_id} />],
            ['Trace ID', e.trace_id && <Clipboard name="trace ID" value={e.trace_id} />],
            ['Request ID', e.request_id && <Clipboard name="request ID" value={e.request_id} />],
            ['Case ID', e.task_id && <Clipboard name="case ID" value={e.task_id} />],
          ]}
        />
        {Object.keys(e.details || {}).length > 0 && (
          <ObjectDetails title="Event data" data={e.details} />
        )}
      </div>
    </details>
  )
}
function parameters(params: URLSearchParams) {
  const api = new URLSearchParams()
  for (const k of fields) {
    const value = params.get(k)
    if (!value) continue
    if (k === 'since' || k === 'until') {
      const local = new Date(value)
      if (!Number.isFinite(local.valueOf())) continue
      if (k === 'until') local.setSeconds(59, 999)
      api.set(k, local.toISOString())
    } else api.set(k === 'event' ? 'event_type' : k + '_id', value)
  }
  const page = Math.max(1, Math.min(100000, parseInt(params.get('page') || '1', 10) || 1))
  api.set('offset', String((page - 1) * pageSize))
  api.set('limit', String(pageSize + 1))
  return { api, page }
}
export default function Audit({ params }: { params: URLSearchParams }) {
  return params.get('view') === 'measures' ? (
    <MeasuresView params={params} />
  ) : (
    <Events params={params} />
  )
}
function Events({ params }: { params: URLSearchParams }) {
  const { api, page } = parameters(params)
  const results = useQuery<AuditEvent[]>('/audit?' + api.toString())
  const count = fields.filter((field) => params.has(field)).length
  function changePage(n: number) {
    const query = new URLSearchParams(params)
    query.set('page', String(n))
    go('/app/audit?' + query.toString())
    window.scrollTo({ top: 0 })
  }
  return (
    <>
      <PageTitle
        title="Audit Trail"
        description="Follow a request from the first policy check to its recorded outcome."
        actions={
          <>
            <Link className="btn muted" href="/app/audit?view=measures">
              <ChartNoAxesCombined size={17} />
              Pilot measures
            </Link>
            <Button kind="muted" onClick={results.reload}>
              <RefreshCw size={16} />
              Refresh
            </Button>
          </>
        }
      />
      <div className="stack">
        <Panel className="filter-panel">
          <details key={params.toString()}>
            <summary>
              <ListFilter size={18} />
              Filters{count > 0 && <Badge tone="info">{count} active</Badge>}
              <ChevronDown size={16} />
            </summary>
            <Filters params={params} />
          </details>
          {count > 0 && (
            <div className="row filter-labels">
              {fields.map(
                (key) =>
                  params.get(key) && (
                    <Badge key={key}>
                      {label(key)} · {params.get(key)}
                    </Badge>
                  ),
              )}
              <Link className="jump" href="/app/audit">
                Clear filters
              </Link>
            </div>
          )}
        </Panel>
        <Panel
          className="event-panel"
          title={params.has('trace') ? 'Trace events' : 'Activity'}
          action={<Badge icon={LockKeyhole}>Read only</Badge>}
        >
          <QueryView query={results}>
            {(rows) => (
              <>
                {rows.length ? (
                  <>
                    <div className="small-note">
                      Newest first · {Intl.DateTimeFormat().resolvedOptions().timeZone}
                    </div>
                    <div className="events">
                      {rows.slice(0, pageSize).map((event) => (
                        <EventRow key={event.event_id} event={event} trace={params.get('trace')} />
                      ))}
                    </div>
                  </>
                ) : (
                  <Empty
                    icon={CalendarClock}
                    title="No visible events"
                    action={count > 0 && <Jump href="/app/audit">Clear filters</Jump>}
                  >
                    Only activity available to your identity appears here.
                  </Empty>
                )}
                {(page > 1 || rows.length > pageSize) && (
                  <div className="row between pagination">
                    <Button
                      className="compact"
                      kind="muted"
                      onClick={() => changePage(page - 1)}
                      disabled={page <= 1}
                    >
                      <ArrowLeft size={15} />
                      Newer
                    </Button>
                    <span className="small-note">Page {page}</span>
                    <Button
                      className="compact"
                      kind="muted"
                      onClick={() => changePage(page + 1)}
                      disabled={rows.length <= pageSize}
                    >
                      Older
                      <ArrowRight size={15} />
                    </Button>
                  </div>
                )}
              </>
            )}
          </QueryView>
        </Panel>
      </div>
    </>
  )
}
