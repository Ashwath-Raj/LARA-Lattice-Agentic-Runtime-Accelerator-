import { ArrowLeft, Download, Printer } from 'lucide-react'
import type { AuditEvent, Evidence, Task } from '../api/domain'
import { useQuery } from '../api/runtime'
import { label, Link, taskLink } from '../components/navigation'
import { Brand, Button, QueryView } from '../components/ui'
import './report.css'

interface CaseBundle {
  exported_at: string
  task: Task
  events: AuditEvent[]
  measures: { model_requests: number; package_ms: number | null }
}

function stamp(iso: string) {
  return new Date(iso).toISOString().slice(0, 19).replace('T', ' ') + ' UTC'
}

function download(bundle: CaseBundle) {
  const file = new Blob([JSON.stringify(bundle, null, 2)], { type: 'application/json' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(file)
  link.download = 'lara-' + bundle.task.task_id + '.json'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

function shorten(text: string, limit: number) {
  if (text.length <= limit) return text
  const part = text.slice(0, limit - 1)
  const last = part.lastIndexOf(' ')
  return (last > limit * 0.6 ? part.slice(0, last) : part) + '…'
}

function excerpt(item: Evidence) {
  const text = item.content
    .replace(/(^|\s)#+\s+/g, ' ')
    .replace(/\*\*/g, '')
    .replace(/\s+/g, ' ')
    .trim()
  return shorten(text, 250)
}

function ReportHeader({ task, section }: { task: Task; section: string }) {
  return (
    <header className="report-heading">
      <Brand />
      <div>
        <strong>{section}</strong>
        <span>
          {task.synthetic ? 'Synthetic data' : task.tenant_id} · {label(task.classification)}
        </span>
      </div>
    </header>
  )
}

function ReviewSnapshot({ task, events, measures, exported_at }: CaseBundle) {
  const result = task.result!
  const report = result.work_package
  const procedure = result.procedure
  const analysis = result.analysis
  const verification = result.verification
  const evidence = result.retrieved_evidence || []
  const reading = result.observations || []
  const review = events.find((event) => event.event_type === 'APPROVAL_DECIDED')
  const receipt = result.simulated_maintenance_execution
  const cited = new Set([...(analysis?.evidence_ids || []), ...(result.research?.evidence_ids || [])])
  const concerns = [...(result.issues || []), ...(verification?.unsupported_claims || [])]
  const scope = [
    task.asset_id,
    task.incident_id || task.inspection_id,
    task.owner_name,
    'Attempt ' + task.attempt,
  ]
    .filter(Boolean)
    .join(' · ')
  return (
    <article className="case-report">
      <section className="report-sheet">
        <ReportHeader
          task={task}
          section={task.request_maintenance ? 'Maintenance review' : 'Investigation report'}
        />
        <div className="report-title">
          <div className="report-label">
            {task.purpose === 'incident_investigation' ? 'Incident investigation' : 'Inspection review'}
            {' / '}
            {label(task.status)}
          </div>
          <h1>{task.title}</h1>
          <p>{scope}</p>
        </div>
        <div className="report-block report-request">
          <h2>Request</h2>
          <p>{shorten(task.prompt, 360)}</p>
          <p className="report-meta">
            <span>Opened {stamp(task.created_at)}</span>
            {report && <span>Prepared {stamp(report.prepared_at)}</span>}
          </p>
        </div>
        <div className="report-summary">
          <h2>{report ? 'Recommendation' : 'Review required'}</h2>
          <p>
            {report?.recommendation ||
              task.error?.message ||
              'This attempt has no verified recommendation.'}
          </p>
          {analysis?.uncertainty && (
            <p>
              <strong>Uncertainty</strong> · {analysis.uncertainty}
            </p>
          )}
          {concerns.map((item, i) => (
            <p key={i}>{item}</p>
          ))}
        </div>
        {!!reading.length && (
          <section className="report-readings">
            <h2>Recorded measurements</h2>
            <table>
              <thead>
                <tr>
                  <th>Measurement</th>
                  <th>Reading</th>
                  <th>Threshold</th>
                  <th>Difference</th>
                </tr>
              </thead>
              <tbody>
                {reading.map((item, i) => {
                  const unit = item.unit === 'degC' ? '°C' : item.unit
                  const delta = item.delta ?? Number((item.value - item.threshold).toFixed(6))
                  return (
                    <tr key={i}>
                      <th scope="row">
                        {label(item.metric).replace('rms', 'RMS')}
                        <span>{stamp(item.observed_at)}</span>
                      </th>
                      <td>
                        <strong>
                          {item.value} {unit}
                        </strong>
                      </td>
                      <td>
                        {item.threshold} {unit}
                      </td>
                      <td>
                        {delta > 0 ? '+' : ''}
                        {delta} {unit}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </section>
        )}
        {procedure && (
          <div className="report-block">
            <h2>Applicable procedure</h2>
            <p>
              {procedure.document_id} · Rev {procedure.revision} · {label(procedure.status)} · Effective{' '}
              {procedure.effective_date}
            </p>
          </div>
        )}
        {verification && (
          <div className="report-block">
            <h2>Verification · {label(verification.verification_status)}</h2>
            <div className="report-checks">
              {verification.checks.map((c) => (
                <div key={c.label}>
                  <strong>{c.passed ? 'Pass' : 'Review'}</strong> {c.label}
                </div>
              ))}
            </div>
          </div>
        )}
        <div className="report-block">
          <h2>Decision history</h2>
          {review ? (
            <>
              <p>
                <strong>
                  {review.details.decision === 'APPROVE' ? 'Approved simulation' : 'Rejected'}
                </strong>{' '}
                · {review.principal_id} · {stamp(review.timestamp)}
              </p>
              <p>{String(review.details.reason || '')}</p>
            </>
          ) : (
            <p>
              {task.status === 'AWAITING_APPROVAL'
                ? 'Pending independent supervisor review. No approval has been recorded.'
                : task.request_maintenance
                  ? 'No maintenance approval was recorded.'
                  : 'Findings only. No maintenance request was made.'}
            </p>
          )}
          {result.approval_id && (
            <p>
              Review record · <code>{result.approval_id}</code>
            </p>
          )}
          {receipt && (
            <p>
              Simulated receipt · <code>{String(receipt.request_id)}</code>
            </p>
          )}
          <p>Maintenance actions are simulated. LARA cannot control equipment or dispatch work.</p>
        </div>
        <footer>
          <code>{task.task_id}</code>
          <span>Exported {stamp(exported_at)}</span>
        </footer>
      </section>
      <section className="report-sheet">
        <ReportHeader task={task} section="Evidence and provenance" />
        <div className="report-title">
          <div className="report-label">
            {task.asset_id} · {task.incident_id || task.inspection_id} · Attempt {task.attempt}
          </div>
          <h2>Evidence ledger</h2>
          <p>
            {evidence.length} records · {result.provider && label(result.provider)} · {result.model}
          </p>
        </div>
        {evidence.map((item, index) => (
          <section key={item.evidence_id} className="report-entry">
            <div className="report-number">{String(index + 1).padStart(2, '0')}</div>
            <div>
              <h3>
                {item.source_title} ·{' '}
                {task.attachments?.find((file) => file.file_id === item.location)?.filename ||
                  item.location}
              </h3>
              <p>{excerpt(item)}</p>
              <div className="report-meta">
                <span>
                  {item.context_only
                    ? 'Supporting context'
                    : cited.has(item.evidence_id)
                      ? 'Cited record'
                      : 'Retrieved record'}
                </span>
                <span>{label(item.classification)}</span>
                <code>{item.evidence_id}</code>
              </div>
            </div>
          </section>
        ))}
        <div className="report-block">
          <h2>Execution trace</h2>
          <p>
            {task.route && 'Graph v' + task.route.graph_version + ' · '}
            {measures.model_requests} model requests · {events.length} events
          </p>
          <p className="report-meta">
            {Object.entries(task.agent_versions || {}).map(([agent, version]) => (
              <span key={agent}>
                {label(agent)} {version}
              </span>
            ))}
          </p>
          <p>
            Download the JSON bundle for the complete recorded excerpts, provenance, decision events and
            trace.
          </p>
        </div>
        <footer>
          <code>{task.trace_id}</code>
          <span>{stamp(exported_at)}</span>
        </footer>
      </section>
    </article>
  )
}

export default function CaseReport({ id }: { id: string }) {
  const bundle = useQuery<CaseBundle>('/tasks/' + encodeURIComponent(id) + '/bundle')
  return (
    <div className="report-page">
      <div className="row between no-print">
        <Link className="jump" href={taskLink(id)}>
          <ArrowLeft size={16} />
          Back to investigation
        </Link>
        <div className="actions">
          <Button
            kind="muted"
            disabled={!bundle.data}
            onClick={() => bundle.data && download(bundle.data)}
          >
            <Download size={16} />
            Download JSON
          </Button>
          <Button disabled={!bundle.data} onClick={() => window.print()}>
            <Printer size={16} />
            Print or save PDF
          </Button>
        </div>
      </div>
      <QueryView query={bundle} loading="Preparing your case report…">
        {(snapshot) => <ReviewSnapshot {...snapshot} />}
      </QueryView>
    </div>
  )
}
