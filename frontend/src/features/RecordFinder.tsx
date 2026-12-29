import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, FileSearch } from 'lucide-react'
import type { Catalogue, Purpose, SourceRecord } from '../api/domain'
import { useQuery } from '../api/runtime'
import { Button, Dialog, Empty, QueryView, when } from '../components/ui'

export function reportId(record: SourceRecord) {
  return record.incident_id || record.inspection_id || ''
}

const pageSize = 8

export default function RecordFinder({
  purpose,
  onSelect,
  onClose,
}: {
  purpose: Purpose
  onSelect: (report: SourceRecord) => void
  onClose: () => void
}) {
  const [input, setInput] = useState('')
  const [term, setTerm] = useState('')
  const [offset, setOffset] = useState(0)
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setTerm(input.trim())
      setOffset(0)
    }, 300)
    return () => window.clearTimeout(timer)
  }, [input])
  const params = new URLSearchParams({
    purpose,
    q: term,
    offset: String(offset),
    limit: String(pageSize + 1),
  })
  const results = useQuery<Catalogue>(
    input.trim() === term ? '/tasks/catalogue?' + params.toString() : null,
  )
  return (
    <Dialog
      title={purpose === 'incident_investigation' ? 'Find an incident' : 'Find an inspection'}
      onClose={onClose}
    >
      <label className="field">
        Search your records
        <input
          type="search"
          data-initial-focus
          maxLength={150}
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Report ID, asset ID or site"
        />
      </label>
      <QueryView query={results} loading="Finding records…">
        {(data) => {
          const rows = data[purpose] || []
          return (
            <>
              <div className="record-options">
                {rows.slice(0, pageSize).map((record) => (
                  <button key={reportId(record)} type="button" onClick={() => onSelect(record)}>
                    <span>
                      <strong>
                        {reportId(record)} · {record.asset_id}
                      </strong>
                      <span className="small-note">
                        {record.site} · {when(record.reported_at)}
                      </span>
                    </span>
                    <ArrowRight size={17} />
                  </button>
                ))}
                {!rows.length && (
                  <Empty icon={FileSearch} title="No matching records">
                    Try a different report, asset or site in your work scope.
                  </Empty>
                )}
              </div>
              <div className="row between">
                <Button kind="muted" disabled={!offset} onClick={() => setOffset(offset - pageSize)}>
                  <ArrowLeft size={15} /> Previous
                </Button>
                <span className="small-note" aria-live="polite">
                  Page {offset / pageSize + 1}
                </span>
                <Button
                  kind="muted"
                  disabled={rows.length <= pageSize}
                  onClick={() => setOffset(offset + pageSize)}
                >
                  Next <ArrowRight size={15} />
                </Button>
              </div>
            </>
          )
        }}
      </QueryView>
    </Dialog>
  )
}
