import { specialistIcon } from '../components/specialists'
import { useState } from 'react'
import {
  Activity,
  History,
  ArrowDownWideNarrow,
  ArrowUpNarrowWide,
  X,
  ArrowRight,
  BookOpenCheck,
  ChevronRight,
  CircleCheckBig,
  ClipboardList,
  FileSearch,
  FolderOpen,
  HardHat,
  LockKeyhole,
  Plus,
  Search,
} from 'lucide-react'
import type { Highway, Task, Purpose } from '../api/domain'
import { useQuery } from '../api/runtime'
import { useAuth } from './auth/AuthContext'
import { useWorkspace } from '../components/layout/AppShell'
import { Empty, Jump, Meta, PageTitle, Panel, QueryView, Status, when, Segments } from '../components/ui'
import {
  Link,
  approvalLink,
  auditLink,
  canInvestigate,
  go,
  has,
  isRunning,
  label,
  routeLink,
  taskLink,
} from '../components/navigation'
import { purposes } from './workflows'
import './overview.css'

export function RouteStrip({ route }: { route: Highway }) {
  const nodes = route.selected_path
    .map((id) => route.nodes.find((node) => node.node_id === id))
    .filter((node) => node !== undefined)
    .filter((node) => node.type === 'agent' || node.type === 'workflow')
  if (!nodes.length)
    return <p className="muted-text small">This request has no authorised agent path.</p>
  return (
    <ol className="route-strip" aria-label="Selected delegation path">
      {nodes.map((node, i) => {
        const specialist = specialistIcon(node.node_id)
        const Icon = specialist ?? ClipboardList
        const linked = route.edges.some(
          (edge) =>
            edge.selected && edge.source === nodes[i - 1]?.node_id && edge.target === node.node_id,
        )
        const stage =
          specialist &&
          route.selected_paths.find(
            (p) => p.path.at(-1) === node.node_id && 'agent:' + p.capability === node.node_id,
          )
        const name = node.type === 'workflow' ? 'Request' : label(node.node_id)
        return (
          <li key={node.node_id} className={linked ? 'connected' : ''}>
            <Link
              aria-label={stage ? 'Trace ' + name + ' on the route map' : 'Open route map for ' + name}
              href={
                routeLink(route.task_id) +
                (stage ? '&stage=' + encodeURIComponent(stage.capability) : '')
              }
            >
              <span className={'node-icon ' + node.type} data-node={node.node_id}>
                <Icon size={23} />
              </span>
              <strong>{name}</strong>
            </Link>
          </li>
        )
      })}
    </ol>
  )
}
export function StartLink() {
  return (
    <Link href="/app/tasks/new" className="btn primary">
      <Plus size={18} />
      Start investigation
    </Link>
  )
}
type Workflow = 'all' | Purpose
function WorkflowPicker({
  rows,
  value,
  onChange,
}: {
  rows: Task[]
  value: Workflow
  onChange: (value: Workflow) => void
}) {
  const option = (text: string, purpose: Workflow) => (
    <>
      {text}
      <span className="workflow-count">
        {purpose === 'all' ? rows.length : rows.filter((row) => row.purpose === purpose).length}
      </span>
    </>
  )
  return (
    <Segments<Workflow>
      name="Investigation type"
      value={value}
      onChange={onChange}
      items={[
        ['all', option('All', 'all')],
        ['incident_investigation', option('Incidents', 'incident_investigation')],
        ['inspection_maintenance', option('Inspections', 'inspection_maintenance')],
      ]}
    />
  )
}

function TaskRows({ rows }: { rows: Task[] }) {
  return (
    <div className="task-rows">
      <div aria-hidden="true" className="task-labels">
        <span>Investigation</span>
        <span>Status</span>
        <span>Updated</span>
      </div>
      {rows.map((task) => {
        const Icon = task.redacted
          ? LockKeyhole
          : task.purpose === 'incident_investigation'
            ? FileSearch
            : HardHat
        return (
          <Link key={task.task_id} href={taskLink(task.task_id)} className="task-item">
            <span className={'case-icon ' + task.purpose}>
              <Icon size={20} />
            </span>
            <span className="task-name">
              <strong>{task.title}</strong>
              <small>
                {[
                  task.asset_id,
                  task.incident_id || task.inspection_id,
                  task.owner_name,
                  'Attempt ' + task.attempt,
                ]
                  .filter(Boolean)
                  .join(' · ')}
              </small>
            </span>
            <Status value={task.status} />
            <time dateTime={task.updated_at}>{when(task.updated_at)}</time>
            <ChevronRight size={17} />
          </Link>
        )
      })}
    </div>
  )
}
function Latest({ row }: { row: Task }) {
  const query = useQuery<Task>('/tasks/' + row.task_id, {
    poll: (t) => (isRunning(t) ? 2000 : t.status === 'AWAITING_APPROVAL' ? 15000 : 0),
  })
  return (
    <QueryView query={query}>
      {(task) => (
        <div className="case-feature">
          <div className="row between">
            <span className="latest-label">
              <History size={16} />
              Latest investigation
            </span>
            <Status value={task.status} />
          </div>
          <div className="stack-xs">
            <h2>
              <Link href={taskLink(task.task_id)}>{task.title}</Link>
            </h2>
            <p className="small-note">
              {[
                task.asset_id,
                task.incident_id || task.inspection_id,
                'Attempt ' + task.attempt,
                when(task.updated_at),
              ]
                .filter(Boolean)
                .join(' · ')}
            </p>
          </div>
          {task.route ? (
            <RouteStrip route={task.route} />
          ) : (
            <div className="case-fallback">
              {task.redacted ? (
                <>
                  <LockKeyhole size={25} />
                  Source details are restricted to the operational team.
                </>
              ) : (
                task.error?.message || 'The runtime is preparing a route for this request.'
              )}
            </div>
          )}
          <div className="row between">
            <Link href={taskLink(task.task_id)} className="btn ink">
              Open investigation
              <ArrowRight size={17} />
            </Link>
            {task.route ? (
              <Jump href={routeLink(task.task_id)}>Explore route</Jump>
            ) : (
              <Jump href={auditLink(task.trace_id)}>View trace</Jump>
            )}
          </div>
        </div>
      )}
    </QueryView>
  )
}
function FirstRun() {
  const { user } = useAuth()
  return (
    <div className="first-run">
      <div className="stack-sm">
        <span className="latest-label">
          <FileSearch size={16} />
          Getting started
        </span>
        <h2>{canInvestigate(user) ? 'Follow the evidence' : 'Review runtime activity'}</h2>
        <p>
          {canInvestigate(user)
            ? 'Choose an incident or inspection. LARA checks what you can access before it routes evidence to the specialists.'
            : 'Follow the events behind each decision. The audit trail shows timestamps, actors and policy outcomes.'}
        </p>
        {canInvestigate(user) ? (
          <Jump href="/app/highways">Preview an Information Highway</Jump>
        ) : (
          <Jump href="/app/audit">See audit trail</Jump>
        )}
      </div>
      <img src="/lattice.svg" width="420" height="194" alt="" />
    </div>
  )
}
function Summary() {
  const { runtime, showRuntime, approvals } = useWorkspace()
  const { user } = useAuth()
  const pending = approvals.data?.filter((a) => a.status === 'PENDING')
  const next = pending?.find((a) => a.can_decide) || pending?.[0]
  return (
    <div className="summary-side">
      <Panel className="runtime-summary">
        <div className="row between">
          <h2>
            <Activity size={19} /> Runtime
          </h2>
          {runtime.data && <Status value={runtime.data.status} />}
        </div>
        <QueryView query={runtime}>
          {(rt) => (
            <Meta
              items={[
                ['Provider', label(rt.model.provider)],
                ['Model', <code>{rt.model.model || 'Rules only'}</code>],
                ['Graph', rt.graph_version ? 'Version ' + rt.graph_version : 'Unavailable'],
              ]}
            />
          )}
        </QueryView>
        <button className="jump" onClick={showRuntime}>
          Runtime details
          <ArrowRight size={16} />
        </button>
      </Panel>
      <Link
        className={'review-summary ' + (next ? 'waiting' : '')}
        href={next ? approvalLink(next.approval_id) : '/app/approvals'}
      >
        <span>
          <CircleCheckBig size={24} />
        </span>
        <div>
          <strong>
            {next
              ? pending!.length + ' pending ' + (pending!.length === 1 ? 'approval' : 'approvals')
              : approvals.error
                ? 'Review queue'
                : pending
                  ? 'No pending approvals'
                  : 'Loading approvals…'}
          </strong>
          <small>
            {next?.can_decide
              ? 'Ready for your decision'
              : next
                ? 'Awaiting supervisor review'
                : has(user, 'auditor')
                  ? 'View decision history'
                  : 'Open approval queue'}
          </small>
        </div>
        <ChevronRight size={18} />
      </Link>
    </div>
  )
}
function queueLink(workflow: Workflow) {
  return '/app/tasks' + (workflow === 'all' ? '' : '?type=' + workflow)
}

function WorkflowShortcuts() {
  return (
    <Panel title="Choose a workflow">
      <div className="split">
        {purposes.map(({ id, name, description, Icon }) => (
          <Link key={id} className="workflow-link" href={'/app/tasks/new?type=' + id}>
            <span className={'case-icon ' + id}>
              <Icon size={20} />
            </span>
            <span>
              <strong>{name}</strong>
              <small>{description}</small>
            </span>
            <ChevronRight size={18} />
          </Link>
        ))}
      </div>
    </Panel>
  )
}

function Recent({ rows }: { rows: Task[] }) {
  const [workflow, choose] = useState<Workflow>('all')
  const matching = workflow === 'all' ? rows : rows.filter((row) => row.purpose === workflow)
  return (
    <Panel
      className="queue-panel"
      title="Recent investigations"
      action={<Jump href={queueLink(workflow)}>View all</Jump>}
    >
      {rows.length > 0 && <WorkflowPicker rows={rows} value={workflow} onChange={choose} />}
      {matching.length ? (
        <TaskRows rows={matching.slice(0, 5)} />
      ) : (
        <Empty
          icon={FolderOpen}
          title={rows.length ? 'No matching investigations' : 'No investigations yet'}
        >
          {rows.length
            ? 'Choose another investigation type to see recent activity.'
            : 'Requests visible to you will appear here.'}
        </Empty>
      )}
    </Panel>
  )
}

export default function Overview() {
  const { user } = useAuth()
  const { tasks } = useWorkspace()
  return (
    <>
      <PageTitle
        title="Overview"
        description={
          canInvestigate(user)
            ? 'Investigate incidents and prepare maintenance requests for review.'
            : 'Inspect decisions, investigation history and runtime activity.'
        }
        actions={
          canInvestigate(user) ? (
            <StartLink />
          ) : (
            <Link className="btn primary" href="/app/audit">
              <BookOpenCheck size={18} />
              Open audit trail
            </Link>
          )
        }
      />
      <div className="stack">
        <div className="columns overview">
          <Panel className="feature-panel">
            <QueryView query={tasks}>
              {(rows) => (rows.length ? <Latest row={rows[0]} /> : <FirstRun />)}
            </QueryView>
          </Panel>
          <Summary />
        </div>
        <QueryView query={tasks}>
          {(rows) =>
            !rows.length && canInvestigate(user) ? <WorkflowShortcuts /> : <Recent rows={rows} />
          }
        </QueryView>
      </div>
    </>
  )
}

export function Investigations({ workflowFilter }: { workflowFilter?: Purpose }) {
  const type = workflowFilter ?? 'all'
  function setType(value: Workflow) {
    go(queueLink(value), true)
  }
  const [oldest, setOldest] = useState(false)
  const { user } = useAuth()
  const { tasks } = useWorkspace()
  const [query, search] = useState('')
  const [filter, setFilter] = useState('all')
  const [limit, show] = useState(20)
  const filtered = !!query || filter !== 'all' || type !== 'all'
  function clearFilters() {
    search('')
    setFilter('all')
    setType('all')
    show(20)
  }
  return (
    <>
      <PageTitle
        title="Investigations"
        description="Search by title, asset, record, owner or trace."
        actions={canInvestigate(user) && <StartLink />}
      />
      <Panel className="queue-panel">
        <div className="queue-heading">
          <WorkflowPicker
            rows={tasks.data ?? []}
            value={type}
            onChange={(value) => {
              setType(value)
              show(20)
            }}
          />
          <button
            className="btn muted compact"
            type="button"
            onClick={() => {
              setOldest(!oldest)
              show(20)
            }}
            aria-label={oldest ? 'Oldest first. Show newest first' : 'Newest first. Show oldest first'}
          >
            {oldest ? <ArrowUpNarrowWide size={16} /> : <ArrowDownWideNarrow size={16} />}
            {oldest ? 'Oldest first' : 'Newest first'}
          </button>
        </div>
        <div className="queue-tools">
          <label>
            <Search size={18} />
            <input
              type="search"
              aria-label="Search investigations"
              placeholder="Search investigations"
              value={query}
              onChange={(event) => {
                search(event.target.value)
                show(20)
              }}
            />
          </label>
          <select
            value={filter}
            aria-label="Filter by status"
            onChange={(e) => {
              setFilter(e.target.value)
              show(20)
            }}
          >
            <option value="all">All statuses</option>
            <option value="running">In progress</option>
            {Array.from(new Set(tasks.data?.map((t) => t.status)))
              .sort()
              .map((status) => (
                <option value={status} key={status}>
                  {label(status)}
                </option>
              ))}
          </select>
        </div>
        <QueryView query={tasks}>
          {(rows) => {
            const matching = rows
              .filter(
                (t) =>
                  (type === 'all' || type === t.purpose) &&
                  (filter === 'all' || filter === t.status || (filter === 'running' && isRunning(t))) &&
                  [
                    t.title,
                    t.asset_id,
                    t.incident_id,
                    t.inspection_id,
                    t.owner_name,
                    t.task_id,
                    t.trace_id,
                  ]
                    .join(' ')
                    .toLowerCase()
                    .includes(query.trim().toLowerCase()),
              )
              .sort((a, b) => (oldest ? 1 : -1) * (Date.parse(a.updated_at) - Date.parse(b.updated_at)))
            const clear = filtered ? (
              <button type="button" className="btn plain compact" onClick={clearFilters}>
                <X size={15} />
                Clear filters
              </button>
            ) : undefined
            if (!matching.length)
              return (
                <Empty
                  icon={FolderOpen}
                  action={clear}
                  title={rows.length ? 'No matches' : 'No investigations yet'}
                >
                  {rows.length
                    ? 'Try another search, investigation type or status.'
                    : 'This workspace has no requests visible to your identity.'}
                </Empty>
              )
            return (
              <>
                <div className="row between queue-result">
                  <span className="small-note" role="status">
                    Showing {Math.min(limit, matching.length)} of {matching.length}{' '}
                    {matching.length === 1 ? 'investigation' : 'investigations'}
                  </span>
                  {clear}
                </div>
                <TaskRows rows={matching.slice(0, limit)} />
                {limit < matching.length && (
                  <button className="btn muted compact" onClick={() => show(limit + 20)}>
                    Load more
                  </button>
                )}
              </>
            )
          }}
        </QueryView>
      </Panel>
    </>
  )
}
