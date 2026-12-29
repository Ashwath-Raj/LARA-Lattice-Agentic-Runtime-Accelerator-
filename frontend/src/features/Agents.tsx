import { useState } from 'react'
import {
  BookOpen,
  ChartNoAxesCombined,
  ChevronRight,
  FlaskConical,
  History,
  Search,
  ShieldCheck,
  Wrench,
} from 'lucide-react'
import type { Agent, Delegation, Task } from '../api/domain'
import { useQuery } from '../api/runtime'
import { has, isRunning, label, Link, taskLink } from '../components/navigation'
import {
  Badge,
  Clipboard,
  Dialog,
  Empty,
  Jump,
  Meta,
  ObjectDetails,
  PageTitle,
  Panel,
  QueryView,
  Status,
  when,
} from '../components/ui'
import { useWorkspace } from '../components/layout/AppShell'
import { useAuth } from './auth/AuthContext'
import './agents.css'

type Version = {
  version_id: string
  content_hash: string
  parent_version?: string
  status: string
  created_at?: string
}
type Tool = {
  tool_id: string
  name: string
  risk_level: string
  description: string
  execution_mode: string
  requires_approval: boolean
  action: string
}
function HistoryDialog({ agent, onClose }: { agent: Agent; onClose: () => void }) {
  const versions = useQuery<Version[]>('/agents/' + encodeURIComponent(agent.agent_id) + '/versions')
  return (
    <Dialog title={agent.name + ' versions'} onClose={onClose}>
      <QueryView query={versions}>
        {(rows) =>
          rows.map((version) => (
            <div className="stack-sm" key={version.version_id}>
              <div className="row between">
                <h3>v{version.version_id}</h3>
                <Status value={version.status} />
              </div>
              <Meta
                items={[
                  ['Parent', version.parent_version || 'Baseline'],
                  ['Created', version.created_at ? when(version.created_at) : 'Built in'],
                  ['Content hash', <Clipboard name="content digest" value={version.content_hash} />],
                ]}
              />
            </div>
          ))
        }
      </QueryView>
    </Dialog>
  )
}
const symbols: Record<string, typeof Search> = {
  'agent:research': Search,
  'agent:analysis': ChartNoAxesCombined,
  'agent:verification': ShieldCheck,
}
function AgentCard({ agent }: { agent: Agent }) {
  const [show, setShow] = useState(false)
  const Icon = symbols[agent.agent_id] || BookOpen
  return (
    <Panel className="agent-card">
      <div className="row between">
        <span className={'agent-symbol ' + agent.role}>
          <Icon size={25} />
        </span>
        <Status value={agent.status} />
      </div>
      <div className="stack-xs">
        <h2>{agent.name}</h2>
        <div className="small-note">Prompt v{agent.current_version}</div>
      </div>
      <p>{agent.description}</p>
      <div className="stack-xs">
        <h4>Capabilities</h4>
        <div className="row">
          {agent.capabilities.map((c) => (
            <Badge key={c} tone="violet">
              {c}
            </Badge>
          ))}
        </div>
      </div>
      <div className="stack-xs">
        <h4>Registered skills</h4>
        <p>{agent.skills.join(' · ')}</p>
      </div>
      <button
        className="jump"
        onClick={() => setShow(true)}
        aria-label={'View ' + agent.name + ' version history'}
      >
        <History size={16} />
        Version history
        <ChevronRight size={15} />
      </button>
      {show && <HistoryDialog agent={agent} onClose={() => setShow(false)} />}
    </Panel>
  )
}
function Grant({ grant }: { grant: Delegation }) {
  return (
    <details className="grant">
      <summary>
        {label(grant.agent_id)} · v{grant.agent_version}
        <span>{grant.evidence_ids.length} references</span>
      </summary>
      <div className="stack-sm">
        <p>{grant.objective}</p>
        <Meta
          items={[
            ['Delegated by', grant.originating_principal_id],
            ['Maximum clearance', label(grant.max_risk_level)],
            ['Permitted sources', grant.allowed_sources.map(label).join(', ') || 'None'],
            ['Tools', grant.allowed_tools.map(label).join(', ') || 'None'],
            ['Deadline', when(grant.expires_at)],
            ['Delegation', <Clipboard value={grant.delegation_id} />],
          ]}
        />
        <ObjectDetails title="Recorded grant" data={grant} />
      </div>
    </details>
  )
}

function Delegations() {
  const { tasks } = useWorkspace()
  const rows = tasks.data?.filter((t) => !t.redacted) || []
  const [id, setId] = useState('')
  const current = rows.find((t) => t.task_id === id) || rows[0]
  const query = useQuery<Task>(current ? '/tasks/' + current.task_id : null, {
    poll: (task) => (isRunning(task) ? 2500 : 0),
  })
  return (
    <Panel title="Delegation history">
      <QueryView query={tasks}>
        {() =>
          current ? (
            <div className="stack-sm">
              <select
                value={current.task_id}
                onChange={(e) => setId(e.target.value)}
                aria-label="Delegations for investigation"
              >
                {rows.map((t) => (
                  <option key={t.task_id} value={t.task_id}>
                    {t.title} · Attempt {t.attempt} · {t.task_id.slice(-6)}
                  </option>
                ))}
              </select>
              <QueryView query={query}>
                {(task) => (
                  <div>
                    {task.result?.delegations?.length ? (
                      task.result.delegations.map((grant) => (
                        <Grant key={grant.delegation_id} grant={grant} />
                      ))
                    ) : (
                      <p className="small-note">No delegation recorded for this case.</p>
                    )}
                  </div>
                )}
              </QueryView>
              <Jump href={taskLink(current.task_id)}>Open investigation</Jump>
            </div>
          ) : (
            <p className="small-note">
              Delegations appear when an investigation in your scope reaches a specialist.
            </p>
          )
        }
      </QueryView>
    </Panel>
  )
}
export default function Agents() {
  const { user } = useAuth()
  const registry = useQuery<Agent[]>('/agents')
  const tools = useQuery<Tool[]>('/tools')
  return (
    <>
      <PageTitle
        title="Agent Fleet"
        description="Each specialist receives a task, a deadline and a limited set of sources and tools."
        actions={
          has(user, 'runtime_admin') && (
            <Link className="btn primary" href="/app/evolution">
              <FlaskConical size={17} />
              Evolution Lab
            </Link>
          )
        }
      />
      <div className="stack">
        <QueryView query={registry}>
          {(agents) => (
            <div className="agent-fleet">
              {agents.map((agent) => (
                <AgentCard key={agent.agent_id} agent={agent} />
              ))}
            </div>
          )}
        </QueryView>
        <div className="split agent-details">
          <Delegations />
          <Panel title="Tool access" action={<Wrench size={20} />}>
            <QueryView query={tools}>
              {(rows) =>
                rows.length ? (
                  <div className="tool-list">
                    {rows.map((tool) => (
                      <div key={tool.tool_id}>
                        <h4>{tool.name}</h4>
                        <p>{tool.description}</p>
                        <div className="row">
                          <Badge>{label(tool.execution_mode)}</Badge>
                          <Badge tone={tool.requires_approval ? 'attention' : 'neutral'}>
                            {tool.requires_approval
                              ? 'Approval required'
                              : label(tool.risk_level) + ' risk'}
                          </Badge>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <Empty icon={Wrench} title="No tools for this identity" />
                )
              }
            </QueryView>
          </Panel>
        </div>
      </div>
    </>
  )
}
