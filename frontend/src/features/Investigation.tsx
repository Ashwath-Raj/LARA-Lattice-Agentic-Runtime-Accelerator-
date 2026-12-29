import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, Clock3, Cpu, FileCheck2, Hourglass, Waypoints } from 'lucide-react'
import type { AuditEvent, Task } from '../api/domain'
import { useQuery } from '../api/runtime'
import { useWorkspace } from '../components/layout/AppShell'
import {
  Badge,
  Clipboard,
  Empty,
  Jump,
  Meta,
  Notice,
  ObjectDetails,
  PageTitle,
  Panel,
  QueryView,
  Segments,
  Status,
  when,
} from '../components/ui'
import {
  Link,
  approvalLink,
  auditLink,
  isRunning,
  label,
  routeLink,
  taskLink,
} from '../components/navigation'
import { RouteStrip } from './Overview'
import { Checks, Findings, Ledger, ReadingGrid, Specialists } from './Evidence'
import CaseActions from './CaseActions'
import { CaseMeasures } from './Measures'
import './case.css'

type Section = 'findings' | 'evidence' | 'specialists' | 'execution'
function Timeline({ task }: { task: Task }) {
  const events = useQuery<AuditEvent[]>('/tasks/' + task.task_id + '/events', {
    poll: isRunning(task) ? 1700 : 0,
  })
  const reload = events.reload
  useEffect(() => {
    reload()
  }, [task.status, reload])
  return (
    <Panel title="Execution timeline" action={<Jump href={auditLink(task.trace_id)}>Full trace</Jump>}>
      <QueryView query={events}>
        {(data) => {
          const rows = [...data]
            .reverse()
            .filter((e) =>
              [
                'TASK_CREATED',
                'TASK_STATE_TRANSITION',
                'MODEL_COMPLETED',
                'RULES_APPLIED',
                'TOOL_EXECUTED',
                'VERIFICATION_COMPLETED',
                'APPROVAL_DECIDED',
                'TOOL_SIMULATED',
                'FOLLOW_UP_CREATED',
                'EXECUTION_INTERRUPTED',
              ].includes(e.event_type),
            )
          return rows.length ? (
            <ol className="timeline">
              {rows.map((event, i) => {
                const details = event.details
                const agent = label(String(details.agent_id || ''))
                const title: Record<string, string> = {
                  FOLLOW_UP_CREATED:
                    event.action === 'task.revise'
                      ? 'Revised request submitted'
                      : 'Another attempt started',
                  TASK_CREATED: 'Request queued',
                  TASK_STATE_TRANSITION: label(String(details.to_status)),
                  MODEL_COMPLETED: agent + ' completed',
                  RULES_APPLIED: agent + ' rules applied',
                  VERIFICATION_COMPLETED: 'Evidence checks · ' + label(String(details.status)),
                  TOOL_EXECUTED: label(event.resource_id || event.action),
                  APPROVAL_DECIDED: 'Supervisor decision · ' + label(String(details.decision)),
                  TOOL_SIMULATED: 'Simulated maintenance receipt',
                }
                return (
                  <li key={event.event_id} data-current={i === rows.length - 1}>
                    <div className="row between">
                      <strong>{title[event.event_type] || label(event.event_type)}</strong>
                      <time dateTime={event.timestamp} title={when(event.timestamp)}>
                        {when(event.timestamp, true)}
                      </time>
                    </div>
                    {typeof details.next_task_id === 'string' && (
                      <Jump href={taskLink(details.next_task_id)}>
                        Open attempt {String(details.attempt)}
                      </Jump>
                    )}
                    {typeof details.duration_ms === 'number' && (
                      <small>
                        {details.duration_ms.toLocaleString()} ms ·{' '}
                        {String(details.model || details.provider || event.principal_id)}
                      </small>
                    )}
                  </li>
                )
              })}
            </ol>
          ) : (
            <p className="small-note">No execution events to display.</p>
          )
        }}
      </QueryView>
    </Panel>
  )
}
function Context({ task }: { task: Task }) {
  return (
    <Panel title="Case details">
      <Meta
        items={[
          ['Owner', task.owner_name],
          ['Workflow', label(task.purpose)],
          ['Attempt', task.attempt],
          ['Created', when(task.created_at)],
          ['Updated', when(task.updated_at)],
          ['Classification', label(task.classification)],
          ['Case ID', <Clipboard name="case ID" value={task.task_id} />],
          ['Trace', <Clipboard name="trace ID" value={task.trace_id} />],
          ...(task.result?.model
            ? [['Model', <code>{task.result.model}</code>] as [string, React.ReactNode]]
            : []),
        ]}
      />
      <div className="case-links">
        <Jump href={auditLink(task.trace_id)}>View audit trail</Jump>
        {task.previous_task_id && <Jump href={taskLink(task.previous_task_id)}>Previous attempt</Jump>}
        {task.memory_id && <Jump href="/app/governance?view=memory">Reviewed memory</Jump>}
      </div>
    </Panel>
  )
}
function ResultView({ task }: { task: Task }) {
  const result = task.result
  const running = isRunning(task)
  const report = result?.work_package
  const records = result?.retrieved_evidence || []
  return (
    <div className="stack">
      {running && (
        <Panel className="stack-sm" aria-live="polite">
          <div className="row">
            <Cpu size={20} />
            <h2>{task.active_agent ? label(task.active_agent) + ' in progress' : label(task.status)}</h2>
          </div>
          <p className="small-note">
            The runtime is working on this case. It will continue if you leave the page.
          </p>
          <div className="run-progress">
            {['QUEUED', 'PLANNING', 'ROUTING', 'RETRIEVING', 'DELEGATING', 'VERIFYING'].map(
              (key, i, all) => (
                <span key={key} data-filled={i <= all.indexOf(task.status)} />
              ),
            )}
          </div>
        </Panel>
      )}
      {task.error && (
        <Notice tone="danger">
          <strong>{label(task.error.code)}</strong>
          <p>{task.error.message}</p>
        </Notice>
      )}
      {result?.issues?.map((issue, i) => (
        <Notice key={i} tone="attention">
          {issue}
        </Notice>
      ))}
      {result?.observations?.length ? (
        <Panel title="Recorded measurements" action={<Badge>{task.asset_id}</Badge>}>
          <ReadingGrid rows={result.observations} />
        </Panel>
      ) : null}
      {report && (
        <Panel
          title={report.action === 'SIMULATED' ? 'Maintenance draft' : 'Investigation result'}
          action={
            <Badge icon={FileCheck2} tone="success">
              Verified
            </Badge>
          }
        >
          <Findings report={report} />
        </Panel>
      )}
      {result?.verification && (
        <Panel>
          <Checks review={result.verification} />
        </Panel>
      )}
      {result?.simulated_maintenance_execution && (
        <Panel title="Simulated receipt" className="stack-sm">
          <Notice tone="success">Supervisor approval recorded. No external dispatch occurred.</Notice>
          <ObjectDetails title="Receipt details" data={result.simulated_maintenance_execution} />
        </Panel>
      )}
      {result?.action_status === 'REJECTED_BY_SUPERVISOR' && (
        <Notice tone="attention">The supervisor rejected this draft. No receipt was issued.</Notice>
      )}
      <Panel title="Original request" className="original-request">
        <p>{task.prompt}</p>
        {task.plan && (
          <details>
            <summary>Work plan and capabilities</summary>
            <ol>
              {task.plan.subtasks.map((step) => (
                <li key={step.agent_id}>
                  <strong>{label(step.agent_id)}</strong> · {step.purpose}
                </li>
              ))}
            </ol>
            <div className="row">
              {task.plan.required_capabilities.map((capability) => (
                <Badge key={capability}>{label(capability)}</Badge>
              ))}
            </div>
          </details>
        )}
      </Panel>
      {records.length > 0 && (
        <Panel title="Source records" action={<Badge tone="info">{records.length} items</Badge>}>
          <Ledger items={records} attachments={task.attachments} taskId={task.task_id} />
        </Panel>
      )}
    </div>
  )
}
function CaseBody({ task, reload }: { task: Task; reload: () => void }) {
  const { refresh } = useWorkspace()
  const [section, setSection] = useState<Section>('findings')
  const [focus, selectEvidence] = useState<string>()
  const result = task.result
  const evidence = result?.retrieved_evidence || []
  const approval = task.approvals?.[0]
  const route = task.route
  useEffect(() => {
    refresh()
  }, [task.status])
  useEffect(() => {
    if (focus && section === 'evidence') {
      const node = document.getElementById('evidence-' + focus) as HTMLDetailsElement | null
      if (node) {
        node.open = true
        node.querySelector('summary')?.focus()
        node.scrollIntoView({ block: 'center' })
      }
    }
  }, [focus, section])
  return (
    <>
      <PageTitle
        title={task.title}
        back={
          <Link href="/app/tasks" className="jump back">
            <ArrowLeft size={16} />
            Investigations
          </Link>
        }
        description={
          <div className="row">
            <Status value={task.status} />
            {task.asset_id && <strong>{task.asset_id}</strong>}
            {task.incident_id || task.inspection_id}
            <span>· Attempt {task.attempt}</span>
          </div>
        }
        actions={<CaseActions task={task} reload={reload} />}
      />
      <div className="stack">
        {approval && (
          <Link
            href={approvalLink(approval)}
            className={'case-approval ' + (task.status === 'AWAITING_APPROVAL' ? 'waiting' : '')}
          >
            <Clock3 size={22} />
            <div>
              <strong>
                {task.status === 'AWAITING_APPROVAL'
                  ? 'Awaiting independent supervisor approval'
                  : 'Maintenance review'}
              </strong>
              <small>
                {task.status === 'AWAITING_APPROVAL'
                  ? 'Review the verified package before a simulated submission.'
                  : 'Inspect the decision, reason and policy record.'}
              </small>
            </div>
            <span>
              Open approval <ArrowRight size={16} />
            </span>
          </Link>
        )}
        {task.redacted ? (
          <div className="columns">
            <div className="stack">
              <Notice tone="policy">
                This identity has access to the trace. The request, route and source material are
                restricted.
              </Notice>
              <Timeline task={task} />
            </div>
            <Context task={task} />
          </div>
        ) : (
          <>
            <Segments<Section>
              name="Case sections"
              items={[
                ['findings', 'Findings'],
                ['evidence', 'Evidence (' + evidence.length + ')'],
                ['specialists', 'Specialists'],
                ['execution', 'Timeline'],
              ]}
              value={section}
              onChange={(next) => {
                setSection(next)
                selectEvidence(undefined)
              }}
            />
            <div className="columns case-columns">
              <div className="stack">
                {section === 'findings' && <ResultView task={task} />}
                {section === 'evidence' && (
                  <Panel title="Evidence ledger">
                    <Ledger
                      items={evidence}
                      attachments={task.attachments}
                      taskId={task.task_id}
                      focus={focus}
                    />
                  </Panel>
                )}
                {section === 'specialists' &&
                  (result?.delegations?.length ? (
                    <Specialists
                      result={result}
                      onEvidence={(id) => {
                        selectEvidence(id)
                        setSection('evidence')
                      }}
                    />
                  ) : (
                    <Panel>
                      <Empty title="No specialist outputs yet" icon={Hourglass}>
                        A specialist can only run after LARA resolves an authorised route.
                      </Empty>
                    </Panel>
                  ))}
                {section === 'execution' && (
                  <>
                    {!isRunning(task) && <CaseMeasures key={task.status} taskId={task.task_id} />}
                    <Timeline task={task} />
                  </>
                )}
              </div>
              <aside className="stack">
                {route && (
                  <Panel
                    className="case-route"
                    title="Information Highway"
                    action={<Waypoints size={19} />}
                  >
                    <RouteStrip route={route} />
                    <div className="row between">
                      <span className="small-note">
                        {route.permitted_sources.length} sources · v{route.graph_version}
                      </span>
                      <Jump href={routeLink(task.task_id)}>Inspect route</Jump>
                    </div>
                  </Panel>
                )}
                <Context task={task} />
                {section !== 'execution' && isRunning(task) && <Timeline task={task} />}
              </aside>
            </div>
          </>
        )}
      </div>
    </>
  )
}
export default function Investigation({ id }: { id: string }) {
  const query = useQuery<Task>('/tasks/' + encodeURIComponent(id), {
    poll: (t) => (isRunning(t) ? 1300 : t.status === 'AWAITING_APPROVAL' ? 12000 : 0),
  })
  return <QueryView query={query}>{(task) => <CaseBody task={task} reload={query.reload} />}</QueryView>
}
