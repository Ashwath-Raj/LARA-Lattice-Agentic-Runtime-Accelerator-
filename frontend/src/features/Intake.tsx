import { useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  FileSearch,
  FileUp,
  HardHat,
  Paperclip,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react'
import type { Accepted, Attachment, Catalogue, Purpose, SourceRecord, Task } from '../api/domain'
import { post, requestKey, useAction, useQuery } from '../api/runtime'
import { useWorkspace } from '../components/layout/AppShell'
import {
  Button,
  Empty,
  ErrorBox,
  Meta,
  Notice,
  PageTitle,
  Panel,
  QueryView,
  when,
} from '../components/ui'
import { go, has, label, Link, taskLink } from '../components/navigation'
import { useAuth } from './auth/AuthContext'
import RecordFinder, { reportId } from './RecordFinder'
import './intake.css'

const purposes: { id: Purpose; name: string; description: string; Icon: typeof FileSearch }[] = [
  {
    id: 'incident_investigation',
    name: 'Incident investigation',
    description: 'Trace an incident to readings and procedure records.',
    Icon: FileSearch,
  },
  {
    id: 'inspection_maintenance',
    name: 'Inspection review',
    description: 'Turn an inspection report into a maintenance draft.',
    Icon: HardHat,
  },
]
function starter(r: SourceRecord) {
  const compare =
    'Compare the readings with the asset limits, check the current procedure and review the maintenance history. Explain any uncertainty.'
  return r.incident_id
    ? 'Investigate ' + r.incident_id + ' on ' + r.asset_id + '. ' + compare
    : 'Review inspection ' + r.inspection_id + ' for ' + r.asset_id + '. ' + compare
}
function fileSize(value: number) {
  return value >= 1048576 ? (value / 1048576).toFixed(1) + ' MB' : Math.ceil(value / 1024) + ' KB'
}
function fileWithType(file: File) {
  if (file.type) return file
  const types: Record<string, string> = {
    md: 'text/markdown',
    txt: 'text/plain',
    json: 'application/json',
    pdf: 'application/pdf',
    png: 'image/png',
    jpeg: 'image/jpeg',
    jpg: 'image/jpeg',
  }
  const mime = types[file.name.split('.').at(-1)?.toLowerCase() || '']
  return mime ? new File([file], file.name, { type: mime }) : file
}

const memoryInstruction = ' Include approved memory from prior cases if available.'
function RequestEditor({ records, source }: { records: Catalogue; source?: Task }) {
  const { user } = useAuth()
  const { runtime, refresh } = useWorkspace()
  const allowRequest = has(user, 'operator', 'supervisor')
  const [purpose, choosePurpose] = useState<Purpose>(
    source?.purpose ||
      (records.incident_investigation?.length ? 'incident_investigation' : 'inspection_maintenance'),
  )
  const [finding, showFinder] = useState(false)
  const [selected, chooseReport] = useState<SourceRecord | undefined>(() =>
    source
      ? records[source.purpose]?.find(
          (r) =>
            r.incident_id === source.incident_id &&
            r.inspection_id === source.inspection_id &&
            r.asset_id === source.asset_id,
        )
      : records[purpose]?.[0],
  )
  const [title, setTitle] = useState(source?.title || '')
  const includedMemory = !!source?.prompt.endsWith(memoryInstruction)
  const [prompt, setPrompt] = useState(
    includedMemory ? source!.prompt.slice(0, -memoryInstruction.length) : source?.prompt || '',
  )
  const [maintenance, setMaintenance] = useState(allowRequest && (source?.request_maintenance ?? true))
  const [retained, retain] = useState(source?.attachments || [])
  const [files, updateFiles] = useState<File[]>([])
  const [progress, setProgress] = useState('')
  const [warning, setWarning] = useState('')
  const [memory, setMemory] = useState(includedMemory)
  const previous = useRef<{ key: string; body: string } | null>(null)
  const uploaded = useRef(new WeakMap<File, Attachment>())
  const action = useAction()
  const catalogue = records[purpose] || []
  const rows =
    selected && !catalogue.some((row) => reportId(row) === reportId(selected))
      ? [selected, ...catalogue]
      : catalogue
  function selectReport(record?: SourceRecord) {
    if (record !== selected) {
      chooseReport(record)
      setEdited(false)
      setPrompt('')
      action.reset()
    }
    showFinder(false)
  }
  const maxSize = runtime.data?.max_upload_bytes
  const template = selected ? starter(selected) : ''
  const input = prompt || (user.synthetic ? template : '')
  const reportWord = purpose === 'incident_investigation' ? 'Incident' : 'Inspection'
  const [edited, setEdited] = useState(false)
  const text = edited ? prompt : input
  const fullPrompt = text.trim() + (memory ? memoryInstruction : '')
  const model = runtime.data?.model
  const offline = ['unreachable', 'model_missing'].includes(model?.status || '')
  function addFiles(items: File[]) {
    if (retained.length + files.length + items.length > 5) {
      setWarning('You can attach up to five reports.')
      return
    }
    if (maxSize && items.some((file) => file.size > maxSize)) {
      setWarning('Each report must be smaller than ' + fileSize(maxSize) + '.')
      return
    }
    if (items.some((file) => !file.size)) {
      setWarning('Empty files cannot be used as evidence.')
      return
    }
    setWarning('')
    updateFiles([...files, ...items.map(fileWithType)])
  }
  async function submit() {
    const ids = retained.map((item) => item.file_id)
    for (const [i, file] of files.entries()) {
      setProgress('Uploading ' + (i + 1) + ' of ' + files.length)
      if (!uploaded.current.has(file)) {
        const form = new FormData()
        form.set('file', file)
        const meta = await post<Attachment>('/files/upload', form)
        uploaded.current.set(file, meta)
      }
      ids.push(uploaded.current.get(file)!.file_id)
    }
    setProgress('Opening investigation…')
    const body = {
      purpose,
      title: title.trim() || null,
      prompt: fullPrompt,
      asset_id: selected?.asset_id || null,
      incident_id: selected?.incident_id || null,
      inspection_id: selected?.inspection_id || null,
      request_maintenance: maintenance,
      attachment_ids: ids,
    }
    const json = JSON.stringify(body)
    if (previous.current?.body !== json) previous.current = { body: json, key: requestKey() }
    return post<Accepted>(
      source ? '/tasks/' + source.task_id + '/revise' : '/tasks',
      body,
      previous.current.key,
    )
  }
  return (
    <>
      {finding && (
        <RecordFinder purpose={purpose} onSelect={selectReport} onClose={() => showFinder(false)} />
      )}
      <form
        className="columns intake"
        onSubmit={(e) => {
          e.preventDefault()
          void action.run(submit, (task) => {
            refresh()
            go(taskLink(task.task_id), true)
          })
        }}
      >
        <Panel className="stack">
          <fieldset className="stack" disabled={action.busy}>
            {source && (
              <Notice tone="attention">
                <strong>Revising attempt {source.attempt}</strong>
                <p>
                  {source.error?.message ||
                    source.result?.issues?.[0] ||
                    source.result?.verification?.unsupported_claims?.[0] ||
                    'Clarify the request or add supporting material.'}
                </p>
                <p>
                  LARA will resolve a new route and check the evidence again. The original trace stays
                  available.
                </p>
              </Notice>
            )}
            {!source && (
              <fieldset>
                <legend className="field">Workflow</legend>
                <div className="purpose-select">
                  {purposes.map(({ id, name, description, Icon }) => (
                    <label key={id}>
                      <input
                        type="radio"
                        className="sr"
                        value={id}
                        name="purpose"
                        checked={purpose === id}
                        onChange={() => {
                          choosePurpose(id)
                          chooseReport(records[id]?.[0])
                          setPrompt('')
                          setEdited(false)
                          action.reset()
                        }}
                      />
                      <Icon size={22} />
                      <strong>{name}</strong>
                      <small>{description}</small>
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
            <div className="field">
              <div className="row between">
                <label htmlFor="report-choice">{reportWord} record</label>
                {rows.length > 8 && (
                  <button type="button" className="jump" onClick={() => showFinder(true)}>
                    <FileSearch size={15} />
                    Search all records
                  </button>
                )}
              </div>
              <select
                id="report-choice"
                value={selected ? reportId(selected) : ''}
                disabled={!rows.length}
                onChange={(e) =>
                  selectReport(rows.find((record) => reportId(record) === e.target.value))
                }
              >
                {rows.map((record) => (
                  <option value={reportId(record)} key={reportId(record)}>
                    {record.incident_id || record.inspection_id} · {record.asset_id} · {record.site}
                  </option>
                ))}
                <option value="">
                  {rows.length ? 'Identify the record in my request' : 'No records available'}
                </option>
              </select>
              {!rows.length ? (
                <Notice tone="attention">
                  No {reportWord.toLowerCase()} records are available in this work scope. Check the
                  source with your workspace administrator.
                </Notice>
              ) : (
                <small>
                  {selected
                    ? 'Reported ' + when(selected.reported_at)
                    : 'Include a single report ID and asset ID in the request.'}
                </small>
              )}
            </div>
            <label className="field">
              Title (optional)
              <input
                placeholder="A short name for the case"
                maxLength={120}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </label>
            <div className="field">
              <div className="row between">
                <label htmlFor="request">Investigation request</label>
                {selected && (
                  <button
                    type="button"
                    className="jump"
                    onClick={() => {
                      setPrompt(template)
                      setEdited(true)
                    }}
                  >
                    <Sparkles size={15} />
                    Use suggested request
                  </button>
                )}
              </div>
              <textarea
                id="request"
                rows={5}
                required
                minLength={10}
                maxLength={4000}
                placeholder="Describe the observation and what you want the specialists to investigate."
                value={text}
                onChange={(e) => {
                  setPrompt(e.target.value)
                  setEdited(true)
                }}
              />
              <small>{fullPrompt.length} / 4,000 characters</small>
            </div>
            <div className="stack-xs">
              <div className="row between">
                <strong className="small">Supporting files (optional)</strong>
                <span className="small-note">{files.length + retained.length} / 5</span>
              </div>
              <label
                className="upload-box"
                onDragOver={(event) => event.preventDefault()}
                onDrop={(event) => {
                  event.preventDefault()
                  addFiles([...event.dataTransfer.files])
                }}
              >
                <input
                  className="sr"
                  type="file"
                  multiple
                  accept=".txt,.md,.json,.pdf,.jpg,.jpeg,.png"
                  onChange={(event) => {
                    addFiles(Array.from(event.currentTarget.files || []))
                    event.currentTarget.value = ''
                  }}
                />
                <FileUp size={20} />
                <strong>Add files or drop them here</strong>
                <small>
                  PDF, TXT, Markdown, JSON, PNG or JPEG
                  {maxSize ? ' · ' + fileSize(maxSize) + ' each' : ''}
                </small>
              </label>
              {warning && <Notice tone="attention">{warning}</Notice>}
              {retained.map((item) => (
                <div className="file-item" key={item.file_id}>
                  <Paperclip size={17} />
                  <span>
                    {item.filename} · {fileSize(item.size_bytes)} · From prior attempt
                  </span>
                  <button
                    className="icon-btn"
                    type="button"
                    aria-label={'Remove ' + item.filename}
                    onClick={() => {
                      retain(retained.filter((row) => row.file_id !== item.file_id))
                      setWarning('')
                    }}
                  >
                    <X size={16} />
                  </button>
                </div>
              ))}
              {files.map((file, i) => (
                <div className="file-item" key={file.name + i}>
                  <Paperclip size={17} />
                  <span>
                    {file.name} · {fileSize(file.size)}
                  </span>
                  <button
                    className="icon-btn"
                    type="button"
                    aria-label={'Remove ' + file.name}
                    onClick={() => {
                      updateFiles(files.filter((_, j) => j !== i))
                      setWarning('')
                    }}
                  >
                    <X size={16} />
                  </button>
                </div>
              ))}
              <p className="small-note">
                Text excerpts can inform the investigation. Images are kept for human review. Files
                upload when you submit.
              </p>
            </div>
            <hr />
            <label className="check-field">
              <input
                type="checkbox"
                checked={memory}
                onChange={(event) => setMemory(event.target.checked)}
              />
              <span>
                Consult reviewed cases
                <small>Include approved summaries for this asset when the route permits them.</small>
              </span>
            </label>
            {allowRequest && (
              <label className="check-field">
                <input
                  type="checkbox"
                  checked={maintenance}
                  onChange={(event) => setMaintenance(event.target.checked)}
                />
                <span>
                  Prepare a maintenance request
                  <small>A different supervisor must review it. Submission is simulated.</small>
                </span>
              </label>
            )}
          </fieldset>
          <ErrorBox error={action.error} />
          {fullPrompt.length > 4000 && (
            <Notice tone="attention">Shorten the request to 4,000 characters.</Notice>
          )}
          <div className="actions">
            <Button
              type="submit"
              disabled={!rows.length || text.trim().length < 10 || fullPrompt.length > 4000}
              busy={action.busy}
            >
              {action.busy ? progress : source ? 'Start revised attempt' : 'Start investigation'}
              <ArrowRight size={17} />
            </Button>
            {!action.busy && (
              <Link className="btn plain" href={source ? taskLink(source.task_id) : '/app/tasks'}>
                Cancel
              </Link>
            )}
          </div>
        </Panel>
        <aside className="stack">
          <Panel title="Request scope" className="intake-side">
            <Meta
              items={[
                ['Identity', user.display_name],
                ['Role', label(user.roles[0])],
                ['Workflow', purposes.find((item) => item.id === purpose)?.name],
                ['Project', user.attributes.project],
                ['Clearance', label(user.attributes.clearance)],
                ['Asset', selected?.asset_id || 'From prompt'],
                ['Model', model ? <code>{model.model || label(model.provider)}</code> : 'Checking…'],
              ]}
            />
            {model && (
              <div className="scope-tip">
                <ShieldCheck size={18} />
                <p>
                  {model.provider === 'rules' ? (
                    'This run uses evidence rules. No request is sent to a model.'
                  ) : (
                    <>
                      The request and selected evidence go to {label(model.provider)}. Keep the request
                      at {label(model.max_classification).toLowerCase()} clearance or below.
                    </>
                  )}
                </p>
              </div>
            )}
          </Panel>
          {offline && (
            <Notice tone="attention">
              The selected model is unavailable. Check the model service before submitting.{' '}
              <button type="button" className="jump" onClick={runtime.reload}>
                Check again
              </button>
            </Notice>
          )}
          {(user.synthetic || runtime.data?.demo) && (
            <Notice tone="neutral">
              Use synthetic information only.
              {user.synthetic && ' Demo identities can be accessed by other users of this workspace.'}
            </Notice>
          )}
          {maintenance && has(user, 'supervisor') && (
            <Notice tone="attention">
              You can’t approve your own request. A second supervisor in the same department is required.
            </Notice>
          )}
        </aside>
      </form>
    </>
  )
}
export default function Intake({ revision }: { revision: string | null }) {
  const { user } = useAuth()
  const source = useQuery<Task>(revision ? '/tasks/' + encodeURIComponent(revision) : null)
  const pin = source.data?.inspection_id || source.data?.incident_id
  const catalogue = useQuery<Catalogue>(
    source.loading ? null : '/tasks/catalogue' + (pin ? '?pin=' + encodeURIComponent(pin) : ''),
  )
  return (
    <>
      <PageTitle
        title={revision ? 'Revise request' : 'New investigation'}
        back={
          <Link className="jump back" href={revision ? taskLink(revision) : '/app/tasks'}>
            <ArrowLeft size={15} />
            {revision ? 'Original investigation' : 'Investigations'}
          </Link>
        }
        description={
          revision
            ? 'Clarify the request, correct its record or update supporting material.'
            : 'Choose the record and describe what needs to be checked.'
        }
      />
      <QueryView query={catalogue}>
        {(rows) =>
          revision ? (
            <QueryView query={source}>
              {(task) =>
                task.created_by === user.principal_id &&
                !task.redacted &&
                ['NEEDS_INPUT', 'NEEDS_REVIEW', 'FAILED', 'EXPIRED'].includes(task.status) ? (
                  <RequestEditor records={rows} source={task} key={task.task_id} />
                ) : (
                  <Panel>
                    <Empty title="Revision unavailable" icon={FileSearch}>
                      Only the owner can revise an unresolved case with current access.
                    </Empty>
                  </Panel>
                )
              }
            </QueryView>
          ) : (
            <RequestEditor records={rows} />
          )
        }
      </QueryView>
    </>
  )
}
