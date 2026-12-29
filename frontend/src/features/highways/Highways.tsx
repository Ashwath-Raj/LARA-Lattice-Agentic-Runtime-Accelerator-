import { useState } from 'react'
import {
  ArrowRight,
  CircleOff,
  Fingerprint,
  LockKeyhole,
  RefreshCw,
  Route,
  Search,
  Waypoints,
} from 'lucide-react'
import type { Highway, PathScore, Purpose, Task } from '../../api/domain'
import { useQuery } from '../../api/runtime'
import { useWorkspace } from '../../components/layout/AppShell'
import {
  Badge,
  Button,
  Clipboard,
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
  pct,
  when,
} from '../../components/ui'
import { canInvestigate, go, label, taskLink } from '../../components/navigation'
import { useAuth } from '../auth/AuthContext'
import Graph from './Graph'
import './highways.css'

const examples: Record<Purpose, string> = {
  incident_investigation:
    'Investigate an incident, compare measurements with asset limits and prepare a maintenance request.',
  inspection_maintenance: 'Review an inspection report and its procedure against maintenance history.',
}
function FactorBars({
  scores,
  weights,
}: {
  scores: Record<string, number>
  weights?: Record<string, number>
}) {
  return (
    <div className="score-bars">
      {Object.entries(scores).map(([key, value]) => (
        <div key={key}>
          <span>
            {label(key)}
            {weights && <small> · {pct(weights[key])} weight</small>}
          </span>
          <strong>{pct(value)}</strong>
          <progress max={1} value={value} aria-label={label(key)} />
        </div>
      ))}
    </div>
  )
}
function Paths({ route, paths }: { route: Highway; paths: PathScore[] }) {
  return (
    <div className="path-scores">
      {paths.map((step, i) => (
        <details key={step.capability + i}>
          <summary>
            <span>{label(step.capability)}</span>
            <span>{pct(step.score)}</span>
          </summary>
          <div className="stack-sm">
            <div className="row path-steps">
              {step.path.map((id, j) => (
                <span key={id}>
                  {j > 0 && <ArrowRight size={14} />}
                  {route.nodes.find((n) => n.node_id === id)?.label || label(id)}
                </span>
              ))}
            </div>
            <FactorBars scores={step.score_components} />
            <code>{step.edge_ids.join(' · ')}</code>
          </div>
        </details>
      ))}
    </div>
  )
}
function RouteReport({
  route,
  recorded,
  reload,
}: {
  route: Highway
  recorded: boolean
  reload: () => void
}) {
  const [group, choose] = useState<'chosen' | 'other'>('chosen')
  const excluded = route.excluded_candidates
  return (
    <div className="stack">
      <div className="row between route-head">
        <div className="row">
          <Status value={route.status} />
          <strong>
            {recorded ? 'Recorded route' : route.task_id === 'preview' ? 'Preview' : 'Current access'}
          </strong>
          <span>{route.nodes.filter((n) => n.selected).length} selected nodes</span>
          <span>Graph v{route.graph_version}</span>
          <span>Score {pct(route.score)}</span>
        </div>
        {!recorded && (
          <Button kind="plain" onClick={reload}>
            <RefreshCw size={15} />
            Refresh route
          </Button>
        )}
      </div>
      {!!route.missing_capabilities.length && (
        <Notice tone="attention">
          No complete path for {route.missing_capabilities.map(label).join(', ')}.
        </Notice>
      )}
      <Graph route={route} key={route.route_id} />
      <div className="split highway-info">
        <div className="stack">
          <Panel title="Route context">
            <div className="intent">{route.intent}</div>
            <Meta
              items={[
                ['Identity', <code>{route.principal_id}</code>],
                ['Purpose', label(route.purpose)],
                ['Resolved', when(route.resolved_at)],
                ['Route ID', <Clipboard value={route.route_id} />],
                ['Graph version', route.graph_version],
                ['Allowed sources', route.permitted_sources.length],
                ['Allowed tools', route.permitted_tools.length],
              ]}
            />
            {route.task_id !== 'preview' && (
              <Jump href={taskLink(route.task_id)}>Open investigation</Jump>
            )}
          </Panel>
          <Panel
            title="Route score"
            action={<strong className="total-score">{pct(route.score)}</strong>}
          >
            <div className="stack">
              <p className="small-note">
                Each factor is averaged across selected paths, then weighted. Access checks happen before
                scoring.
              </p>
              <FactorBars scores={route.score_components} weights={route.weights} />
            </div>
          </Panel>
          <Panel
            title="Excluded candidates"
            action={
              <Badge tone="policy" icon={LockKeyhole}>
                {excluded.length} reasons
              </Badge>
            }
          >
            {excluded.length ? (
              <div className="stack-sm">
                {excluded.map((item, i) => (
                  <div className="exclusion" key={i}>
                    <CircleOff size={17} />
                    <div>
                      <strong>{label(item.reason_code)}</strong>
                      <p className="small-note">
                        {item.node_id
                          ? label(item.node_id) + (item.revision ? ' · Rev ' + item.revision : '')
                          : item.reason_code === 'RESTRICTED_SOURCE'
                            ? 'Source details withheld by policy.'
                            : item.reason_code === 'TRAVERSAL_BOUND'
                              ? 'The configured traversal limit was reached.'
                              : 'This request is outside the permitted scope.'}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="small-note">No exclusions were returned.</p>
            )}
          </Panel>
        </div>
        <Panel title="Capability paths">
          <div className="stack-sm">
            <p className="small-note">
              Expand a capability to inspect the dependencies LARA followed and the factors behind its
              score.
            </p>
            <Segments<'chosen' | 'other'>
              name="Path type"
              items={[
                ['chosen', 'Selected (' + route.selected_paths.length + ')'],
                ['other', 'Alternatives (' + route.alternatives.length + ')'],
              ]}
              value={group}
              onChange={choose}
            />
            {(group === 'chosen' ? route.selected_paths : route.alternatives).length ? (
              <Paths
                route={route}
                paths={group === 'chosen' ? route.selected_paths : route.alternatives}
              />
            ) : (
              <Empty icon={Route} title="No paths here">
                No matching paths were returned for this request.
              </Empty>
            )}
          </div>
        </Panel>
      </div>
    </div>
  )
}

function Preview() {
  const [purpose, setPurpose] = useState<Purpose>('incident_investigation')
  const [intent, write] = useState(examples.incident_investigation)
  const [attachments, toggle] = useState(false)
  const [body, setBody] = useState({ intent, purpose, attachments })
  const result = useQuery<Highway>('/graph/routes/preview', { preview: body })
  return (
    <>
      <Panel className="preview-panel">
        <form
          className="preview"
          onSubmit={(event) => {
            event.preventDefault()
            const next = { intent: intent.trim(), purpose, attachments }
            if (JSON.stringify(next) === JSON.stringify(body)) result.reload()
            else setBody(next)
          }}
        >
          <label className="field">
            Purpose
            <select
              value={purpose}
              onChange={(e) => {
                const next = e.target.value as Purpose
                if (intent === examples[purpose]) write(examples[next])
                setPurpose(next)
              }}
            >
              <option value="incident_investigation">Incident investigation</option>
              <option value="inspection_maintenance">Inspection review</option>
            </select>
          </label>
          <label className="field">
            Task intent
            <input
              value={intent}
              required
              minLength={3}
              maxLength={4000}
              onChange={(e) => write(e.target.value)}
            />
          </label>
          <Button type="submit" disabled={intent.trim().length < 3} busy={result.loading}>
            <Search size={17} />
            Resolve
          </Button>
          <div className="row preview-hint">
            <label className="check-field">
              <input
                type="checkbox"
                checked={attachments}
                onChange={(event) => toggle(event.target.checked)}
              />
              Include attachments
            </label>
            <span className="small-note">
              A preview checks permissions without reading source content or running agents.
            </span>
          </div>
        </form>
      </Panel>
      <QueryView query={result} loading="Resolving accessible paths…">
        {(route) => <RouteReport route={route} reload={result.reload} recorded={false} />}
      </QueryView>
    </>
  )
}
function Saved({ id }: { id: string }) {
  const { user } = useAuth()
  const [selection, setSelection] = useState<'recorded' | 'current'>()
  const original = useQuery<Task>('/tasks/' + encodeURIComponent(id))
  const mine = original.data?.created_by === user.principal_id
  const mode = selection || (mine ? 'recorded' : 'current')
  const current = useQuery<Highway>(
    original.data && !original.data.redacted && mode === 'current'
      ? '/graph/routes/resolve?task_id=' + encodeURIComponent(id)
      : null,
  )
  return (
    <QueryView query={original}>
      {(task) =>
        task.redacted ? (
          <Notice tone="policy">
            This investigation is outside your operational scope. Choose a visible investigation or start
            a preview.
          </Notice>
        ) : (
          <>
            <div className="row between">
              <Segments<'recorded' | 'current'>
                name="Resolution mode"
                value={mode}
                items={[
                  ['recorded', 'Recorded route'],
                  ['current', 'Resolve as ' + user.display_name],
                ]}
                onChange={setSelection}
              />
              <Jump href={taskLink(id)}>Open case</Jump>
            </div>
            {mode === 'recorded' ? (
              task.route ? (
                <>
                  <p className="small-note">
                    Snapshot from attempt {task.attempt} by {task.owner_name}. Later permission changes
                    can affect a new resolution.
                  </p>
                  <RouteReport route={task.route} recorded reload={original.reload} />
                </>
              ) : (
                <Panel>
                  <Empty
                    icon={Waypoints}
                    title="No recorded route"
                    action={
                      <Button kind="muted" onClick={original.reload}>
                        Refresh case
                      </Button>
                    }
                  >
                    The investigation has no recorded route yet. You can still preview your current
                    access.
                  </Empty>
                </Panel>
              )
            ) : (
              <QueryView query={current}>
                {(route) => <RouteReport route={route} recorded={false} reload={current.reload} />}
              </QueryView>
            )}
          </>
        )
      }
    </QueryView>
  )
}
export default function Highways({ params }: { params: URLSearchParams }) {
  const { user } = useAuth()
  const { tasks, switchAccount } = useWorkspace()
  const id = params.get('task') || ''
  const options = tasks.data?.filter((row) => !row.redacted) || []
  return (
    <>
      <PageTitle
        title="Information Highways"
        description="See how LARA routes work through the records, agents and tools your identity can use."
        actions={
          user.synthetic && (
            <Button kind="muted" onClick={switchAccount}>
              <Fingerprint size={18} />
              Switch identity
            </Button>
          )
        }
      />
      <div className="stack">
        <div className="row between">
          <select
            aria-label="Investigation to resolve"
            className="case-picker"
            value={id}
            onChange={(event) =>
              go(
                '/app/highways' +
                  (event.target.value ? '?task=' + encodeURIComponent(event.target.value) : ''),
              )
            }
          >
            <option value="">Preview a request</option>
            {id && !options.some((t) => t.task_id === id) && (
              <option value={id}>Selected investigation</option>
            )}
            {options.map((row) => (
              <option value={row.task_id} key={row.task_id}>
                {row.title} · Attempt {row.attempt} · {row.task_id.slice(-6)}
              </option>
            ))}
          </select>
          <Badge icon={Fingerprint} tone="violet">
            {user.display_name} · {label(user.roles[0])}
          </Badge>
        </div>
        <ErrorBox error={tasks.error} retry={tasks.reload} />
        {id ? (
          <Saved key={id} id={id} />
        ) : canInvestigate(user) ? (
          <Preview />
        ) : (
          <Panel>
            <Empty
              icon={LockKeyhole}
              title="Route discovery is restricted"
              action={<Jump href="/app/audit">Inspect audit trail</Jump>}
            >
              Your role can inspect workflow events without reading underlying records.
            </Empty>
          </Panel>
        )}
      </div>
    </>
  )
}
