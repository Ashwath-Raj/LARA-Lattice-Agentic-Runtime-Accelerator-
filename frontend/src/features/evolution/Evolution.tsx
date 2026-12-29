import { useState } from 'react'
import {
  ArrowRight,
  FlaskConical,
  GitBranch,
  Plus,
  RefreshCw,
  ScanSearch,
  Waypoints,
} from 'lucide-react'
import type { Agent } from '../../api/domain'
import { post, useAction, useQuery } from '../../api/runtime'
import {
  Badge,
  Button,
  Clipboard,
  Dialog,
  Empty,
  ErrorBox,
  Jump,
  PageTitle,
  Panel,
  QueryView,
  Segments,
  Status,
  when,
} from '../../components/ui'
import { auditLink, go, label, Link } from '../../components/navigation'
import type { Signal, Proposal, SignalSet } from './types'
import Candidate from './Candidate'
import './evolution.css'

const link = (id: string) => '/app/evolution?proposal=' + encodeURIComponent(id)

function Build({
  signal,
  options,
  onCreate,
}: {
  signal: Signal
  options: SignalSet['options']
  onCreate: (p: Proposal) => void
}) {
  const available = Object.keys(options).filter((key) => !signal.active_controls[key])
  const [strategy, choose] = useState(
    available.includes(signal.suggested_strategy) ? signal.suggested_strategy : available[0],
  )
  const [confirm, setConfirm] = useState(false)
  const agents = useQuery<Agent[]>('/agents')
  const action = useAction()
  const option = options[strategy]
  const agent = agents.data?.find((a) => a.agent_id === signal.agent_id)
  return (
    <div className="stack">
      <Panel className="stack signal-detail">
        <div className="row between">
          <Badge tone="violet" icon={ScanSearch}>
            Observed signal
          </Badge>
          <Jump href={auditLink(signal.trace_id)}>Open trace</Jump>
        </div>
        <div className="stack-xs">
          <h2>{label(signal.failure_type)}</h2>
          <p className="small-note">
            {label(signal.agent_id)} · {when(signal.created_at)}
            {signal.synthetic ? ' · Synthetic' : ''}
          </p>
        </div>
        <div className="observed">
          <p>{signal.observed_output}</p>
        </div>
        {signal.expected_behaviour && (
          <div className="stack-xs">
            <h4>Expected behaviour</h4>
            <p>{signal.expected_behaviour}</p>
          </div>
        )}
        <div className="row between">
          <span className="small-note">Trace ID</span>
          <Clipboard value={signal.trace_id} />
        </div>
      </Panel>
      <Panel title="Propose a change">
        {option ? (
          <div className="stack">
            <label className="field">
              Strategy
              <select value={strategy} onChange={(e) => choose(e.target.value)}>
                {Object.entries(options).map(([key, item]) => (
                  <option key={key} value={key} disabled={signal.active_controls[key]}>
                    {item.name}
                    {signal.active_controls[key]
                      ? ' · Active'
                      : key === signal.suggested_strategy
                        ? ' · Suggested'
                        : ''}
                  </option>
                ))}
              </select>
            </label>
            <div className="stack-xs">
              <h4>Diagnosis</h4>
              <p>{option.diagnosis}</p>
            </div>
            <div className="stack-xs">
              <h4>Proposed {label(option.target_type).toLowerCase()} change</h4>
              <div className="diff-add">
                <Plus size={17} />
                <p>{option.instruction}</p>
              </div>
            </div>
            <ErrorBox error={agents.error} retry={agents.reload} />
            <div className="row between">
              <span className="small-note">
                {agent ? agent.name + ' · Active v' + agent.current_version : 'Loading active version…'}
              </span>
              <Button
                disabled={!agent}
                onClick={() => {
                  action.reset()
                  setConfirm(true)
                }}
              >
                Create candidate
                <ArrowRight size={16} />
              </Button>
            </div>
          </div>
        ) : (
          <Empty icon={GitBranch} title="All registered controls are active">
            No further change is available for this specialist.
          </Empty>
        )}
      </Panel>
      {confirm && (
        <Dialog title="Create a candidate?" onClose={() => !action.busy && setConfirm(false)}>
          <p>
            Save “{option.name}” for {label(signal.agent_id)}. The active version stays in place until
            evaluation and administrator approval.
          </p>
          <ErrorBox error={action.error} />
          <div className="actions">
            <Button kind="muted" disabled={action.busy} onClick={() => setConfirm(false)}>
              Back
            </Button>
            <Button
              busy={action.busy}
              onClick={() =>
                void action.run(
                  () =>
                    post<Proposal>('/evolution/proposals', { signal_id: signal.failure_id, strategy }),
                  onCreate,
                )
              }
            >
              Create candidate
            </Button>
          </div>
        </Dialog>
      )}
    </div>
  )
}
export default function Evolution({ params }: { params: URLSearchParams }) {
  const signals = useQuery<SignalSet>('/evolution/signals')
  const proposals = useQuery<Proposal[]>('/evolution/proposals')
  const [signalId, setSignal] = useState('')
  const proposal = params.get('proposal')
  const tab = proposal || params.get('tab') === 'proposals' ? 'proposals' : 'signals'
  const reload = () => {
    proposals.reload()
    signals.reload()
  }
  return (
    <>
      <PageTitle
        title="Evolution Lab"
        description="Trace a failure to a proposed change and compare it with the active version."
        actions={
          <Button kind="muted" onClick={reload}>
            <RefreshCw size={16} />
            Refresh
          </Button>
        }
      />
      <div className="stack">
        <div className="row between">
          <Segments<'signals' | 'proposals'>
            name="Evolution views"
            value={tab}
            items={[
              ['signals', 'Signals' + (signals.data ? ' (' + signals.data.signals.length + ')' : '')],
              ['proposals', 'Candidates' + (proposals.data ? ' (' + proposals.data.length + ')' : '')],
            ]}
            onChange={(id) => go('/app/evolution?tab=' + id)}
          />
          <Badge tone="violet" icon={FlaskConical}>
            Runtime admin
          </Badge>
        </div>
        {tab === 'signals' ? (
          <QueryView query={signals}>
            {(data) => {
              const selected = data.signals.find((s) => s.failure_id === signalId) || data.signals[0]
              if (!selected)
                return (
                  <Panel>
                    <Empty icon={Waypoints} title="No signals recorded">
                      Reviewer feedback and failed verification checks appear here with their source
                      trace.
                    </Empty>
                  </Panel>
                )
              return (
                <div className="lab-grid">
                  <Panel className="lab-list">
                    {data.signals.map((row) => (
                      <button
                        type="button"
                        key={row.failure_id}
                        aria-pressed={row === selected}
                        onClick={() => setSignal(row.failure_id)}
                      >
                        <div className="row between">
                          <Badge tone="violet">{label(row.agent_id)}</Badge>
                          {row.synthetic && <span>Synthetic</span>}
                        </div>
                        <strong>{label(row.failure_type)}</strong>
                        <time>{when(row.created_at)}</time>
                      </button>
                    ))}
                  </Panel>
                  <Build
                    key={selected.failure_id}
                    signal={selected}
                    options={data.options}
                    onCreate={(p) => {
                      reload()
                      go(link(p.proposal_id))
                    }}
                  />
                </div>
              )
            }}
          </QueryView>
        ) : (
          <QueryView query={proposals}>
            {(rows) => {
              const id = proposal || rows[0]?.proposal_id
              if (!id)
                return (
                  <Panel>
                    <Empty
                      icon={GitBranch}
                      title="No candidates yet"
                      action={<Jump href="/app/evolution">View signals</Jump>}
                    >
                      Start with a trace and select a registered change to compare.
                    </Empty>
                  </Panel>
                )
              return (
                <div className="lab-grid">
                  <Panel className="lab-list">
                    {rows.map((row) => (
                      <Link
                        href={link(row.proposal_id)}
                        key={row.proposal_id}
                        aria-current={row.proposal_id === id ? 'true' : undefined}
                      >
                        <Status value={row.status} />
                        <strong>{row.change_summary}</strong>
                        <span>
                          {label(row.target_id)} · v{row.candidate_version}
                        </span>
                        <time>{when(row.created_at)}</time>
                      </Link>
                    ))}
                  </Panel>
                  <Candidate id={id} key={id} onChange={reload} />
                </div>
              )
            }}
          </QueryView>
        )}
      </div>
    </>
  )
}
