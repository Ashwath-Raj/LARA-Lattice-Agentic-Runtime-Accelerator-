import {
  ArrowUpRight,
  BookMarked,
  Check,
  CheckCircle2,
  ChevronDown,
  CircleAlert,
  FileText,
  Paperclip,
  ShieldCheck,
} from 'lucide-react'
import type { Attachment, Evidence, Observation, Result, Verification, WorkPackage } from '../api/domain'
import { getApiBaseUrl } from '../api/transport'
import {
  Badge,
  Clipboard,
  Empty,
  Meta,
  Notice,
  ObjectDetails,
  Panel,
  Status,
  when,
} from '../components/ui'
import { label } from '../components/navigation'
import './evidence.css'

// Both marks share a zero-based scale. Signed measurements stay numeric.
function Comparison({ value, threshold, above }: { value: number; threshold: number; above: boolean }) {
  const extent = Math.max(value, threshold)
  if (!Number.isFinite(extent) || value < 0 || threshold < 0 || extent === 0) return null
  const position = (n: number) => (n / extent) * 90 + '%'
  return (
    <div className="comparison" data-above={above} aria-hidden="true">
      <span style={{ width: position(value) }} />
      <i style={{ left: position(threshold) }} />
    </div>
  )
}

export function ReadingGrid({ rows }: { rows: Observation[] }) {
  return (
    <div className="reading-grid">
      {rows.map((row, i) => {
        const unit = row.unit === 'degC' ? '°C' : row.unit
        const diff = row.delta ?? Number((row.value - row.threshold).toFixed(6))
        return (
          <article className="reading" key={row.metric + i}>
            <div className="row between">
              <h4>{label(row.metric).replace('rms', 'RMS')}</h4>
              <time dateTime={row.observed_at} title={when(row.observed_at)}>
                {when(row.observed_at, true)}
              </time>
            </div>
            <div className="row between reading-stats">
              <div className="reading-value">
                {row.value} <span>{unit}</span>
              </div>
              <Badge
                tone={row.above_threshold ? 'attention' : 'success'}
                icon={row.above_threshold ? ArrowUpRight : Check}
              >
                {diff === 0
                  ? 'At threshold'
                  : Math.abs(diff) + ' ' + unit + (diff > 0 ? ' above' : ' below')}
              </Badge>
            </div>
            <Comparison value={row.value} threshold={row.threshold} above={row.above_threshold} />
            <div className="reading-threshold">
              Review threshold{' '}
              <strong>
                {row.threshold} {unit}
              </strong>
            </div>
          </article>
        )
      })}
    </div>
  )
}

export function Findings({ report }: { report: WorkPackage }) {
  return (
    <div className="stack-sm">
      <h3>Recommendation</h3>
      <p>{report.recommendation}</p>
      <div className="uncertainty">
        <h4>What remains uncertain</h4>
        <p>{report.uncertainty}</p>
      </div>
      {report.procedure && (
        <div className="procedure-line">
          <BookMarked size={18} />
          <span>
            <strong>
              {report.procedure.document_id} · Rev {report.procedure.revision}
            </strong>
            <small>Effective {report.procedure.effective_date}</small>
          </span>
          <Status value={report.procedure.status} />
        </div>
      )}
    </div>
  )
}

export function Checks({ review }: { review: Verification }) {
  return (
    <div className="stack-sm">
      <div className="row between">
        <h3>Verification</h3>
        <Status value={review.verification_status} />
      </div>
      <ul className="checks">
        {review.checks.map((item) => (
          <li key={item.label}>
            {item.passed ? (
              <CheckCircle2 aria-label="Passed" size={17} />
            ) : (
              <CircleAlert className="flag" aria-label="Review needed" size={17} />
            )}{' '}
            {item.label}
          </li>
        ))}
      </ul>
      {review.unsupported_claims.map((issue, i) => (
        <Notice key={i} tone="attention">
          {issue}
        </Notice>
      ))}
      {review.sop_reference && (
        <p className="small-note">Procedure checked against {review.sop_reference}</p>
      )}
    </div>
  )
}

export function Ledger({
  items,
  focus,
  attachments = [],
  taskId,
}: {
  items: Evidence[]
  focus?: string
  attachments?: Attachment[]
  taskId?: string
}) {
  if (!items.length && !attachments.length)
    return (
      <Empty title="No evidence to display" icon={FileText}>
        Only permitted records appear in this ledger.
      </Empty>
    )
  return (
    <div className="ledger">
      {items.map((item, index) => (
        <details
          key={item.evidence_id}
          open={focus === item.evidence_id}
          id={'evidence-' + item.evidence_id}
        >
          <summary>
            <span className="reference">E{index + 1}</span>
            <span className="evidence-name">
              {item.source_title}
              <small>
                {item.location} · Rev {item.source_revision}
              </small>
            </span>
            <span className="evidence-type">
              <Badge tone={item.context_only ? 'neutral' : 'info'}>
                {item.context_only ? 'Context only' : 'Source'}
              </Badge>
            </span>
            <ChevronDown size={16} />
          </summary>
          <div className="stack-sm evidence-body">
            <div className="row">
              <Badge icon={ShieldCheck} tone="policy">
                {label(item.classification)}
              </Badge>
              {item.provenance.synthetic && <Badge>Synthetic</Badge>}
            </div>
            <p className="excerpt">{item.content}</p>
            <Meta
              items={[
                ['Source', <code>{item.source_id}</code>],
                ['Record ID', item.provenance.record_id],
                ['Revision', item.source_revision],
                ['Source date', item.provenance.timestamp || 'Unspecified'],
                ['Retrieved', when(item.retrieved_at)],
                ['Route', <code>{item.provenance.route_id}</code>],
                ['Evidence ID', <Clipboard value={item.evidence_id} />],
                ['SHA-256', <Clipboard value={item.provenance.sha256} name="digest" />],
              ]}
            />
          </div>
        </details>
      ))}
      {attachments.length > 0 && (
        <div className="stack-xs attachments">
          <h4>Original attachments</h4>
          {attachments.map((file) => (
            <a
              key={file.file_id}
              href={
                getApiBaseUrl() +
                '/files/' +
                encodeURIComponent(file.file_id) +
                '/download?task_id=' +
                encodeURIComponent(taskId || '')
              }
              download
            >
              <Paperclip size={15} /> {file.filename} · {Math.ceil(file.size_bytes / 1024)} KB
            </a>
          ))}
        </div>
      )}
    </div>
  )
}

export function Specialists({
  result,
  onEvidence,
}: {
  result: Result
  onEvidence: (id: string) => void
}) {
  const { research, analysis, verification } = result
  const evidence = result.retrieved_evidence || []
  const links = (ids: string[]) => (
    <div className="row">
      {ids.map((id) => {
        const index = evidence.findIndex((item) => item.evidence_id === id)
        return (
          index !== -1 && (
            <button type="button" className="citation" key={id} onClick={() => onEvidence(id)}>
              E{index + 1} · {evidence[index].location}
              <ArrowUpRight size={13} />
            </button>
          )
        )
      })}
    </div>
  )
  return (
    <div className="stack">
      {(['research', 'analysis', 'verification'] as const).map((role, index) => {
        const output = result[role]
        const grant = result.delegations?.find((row) => row.agent_id === 'agent:' + role)
        return (
          <Panel key={role} className="specialist">
            <div className="row between">
              <div className="row">
                <span className="agent-number">0{index + 1}</span>
                <h2>{label(role)}</h2>
              </div>
              {output && (
                <Badge tone="violet">
                  v{output.version} · {label(output.mode)}
                </Badge>
              )}
            </div>
            {grant && <p className="muted-text small">{grant.objective}</p>}
            {!output && (
              <p className="small-note">{grant ? 'No output recorded.' : 'No delegation recorded.'}</p>
            )}
            {role === 'research' && research && (
              <>
                <h4>Selected references</h4>
                {links(research.evidence_ids)}
                {research.unresolved_questions.length > 0 && (
                  <>
                    <h4>Open questions</h4>
                    <ul>
                      {research.unresolved_questions.map((q, i) => (
                        <li key={i}>{q}</li>
                      ))}
                    </ul>
                  </>
                )}
              </>
            )}
            {role === 'analysis' && analysis && (
              <>
                <h4>Recorded facts</h4>
                {analysis.facts.map((item) => (
                  <div key={item.evidence_id} className="stack-xs">
                    <p className="fact">{item.claim}</p>
                    {links([item.evidence_id])}
                  </div>
                ))}
                {!!analysis.observation_notes?.length && (
                  <>
                    <h4>Specialist observations</h4>
                    <ul>
                      {analysis.observation_notes.map((note, i) => (
                        <li key={i}>{note}</li>
                      ))}
                    </ul>
                  </>
                )}
                <h4>
                  {analysis.observation_notes ? 'Hypotheses for review' : 'Proposed interpretations'}
                </h4>
                {analysis.hypotheses.length ? (
                  <ul>
                    {analysis.hypotheses.map((h, i) => (
                      <li key={i}>{h}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="small-note">No hypothesis proposed.</p>
                )}
                <h4>Recommendation</h4>
                <p>{analysis.recommendation}</p>
                <h4>Uncertainty</h4>
                <p>{analysis.uncertainty}</p>
              </>
            )}
            {role === 'verification' && verification && <Checks review={verification} />}
            {grant && <ObjectDetails title="Delegation and version" data={grant} />}
            {output && <ObjectDetails title="Structured output" data={output} />}
          </Panel>
        )
      })}
    </div>
  )
}
