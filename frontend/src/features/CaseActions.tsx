import { useState } from 'react'
import { BookPlus, Download, MessageSquarePlus, PencilLine, RotateCcw, XCircle } from 'lucide-react'
import type { Accepted, Task } from '../api/domain'
import { post, requestKey, useAction } from '../api/runtime'
import { getApiBaseUrl } from '../api/transport'
import { Button, Clipboard, Dialog, ErrorBox, Notice } from '../components/ui'
import { go, has, isRunning, Link, taskLink } from '../components/navigation'
import { useWorkspace } from '../components/layout/AppShell'
import { useAuth } from './auth/AuthContext'

type Operation = 'feedback' | 'cancel' | 'rerun' | 'publish'
const titles: Record<Operation, string> = {
  feedback: 'Send reviewer feedback',
  cancel: 'Cancel investigation',
  rerun: 'Start a new attempt',
  publish: 'Release a case summary',
}

function Feedback({ task, onClose }: { task: Task; onClose: () => void }) {
  const [id, setId] = useState('')
  const [message, write] = useState('')
  const feedback = useAction()
  if (id)
    return (
      <div className="stack">
        <Notice tone="success">Feedback recorded for administrator review.</Notice>
        <Clipboard name="signal ID" value={id} />
        <Button onClick={onClose}>Done</Button>
      </div>
    )
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault()
        const form = new FormData(e.currentTarget)
        const target = form.get('target')
        const kind = form.has('correction') ? 'CORRECTION' : 'FEEDBACK'
        void feedback.run(
          () =>
            post<{ signal_id: string }>('/tasks/' + task.task_id + '/feedback', {
              target,
              kind,
              message: message.trim(),
            }),
          (value) => setId(value.signal_id),
        )
      }}
    >
      <label className="field">
        Specialist
        <select name="target">
          <option value="agent:research">Research</option>
          <option value="agent:analysis">Analysis</option>
          <option value="agent:verification">Verification</option>
        </select>
      </label>
      <label className="field">
        What did the specialist miss?
        <textarea
          minLength={10}
          maxLength={800}
          value={message}
          onChange={(e) => write(e.target.value)}
          required
        />
        <small>
          Describe the issue without including private source content. Administrators with access to this
          case can read the note in Evolution Lab.
        </small>
      </label>
      <label className="check-field">
        <input type="checkbox" name="correction" />
        <span>
          This is a correction<small>Count this note as a correction in pilot measures.</small>
        </span>
      </label>
      <ErrorBox error={feedback.error} />
      <Button type="submit" busy={feedback.busy} disabled={message.trim().length < 10}>
        Submit feedback
      </Button>
    </form>
  )
}
function Publish({ task, refresh }: { task: Task; refresh: () => void }) {
  const action = useAction()
  const [reason, update] = useState('')
  return (
    <form
      className="stack"
      onSubmit={(event) => {
        event.preventDefault()
        const retention_days = Number(new FormData(event.currentTarget).get('days'))
        void action.run(
          () => post('/memory/from-task/' + task.task_id, { reason: reason.trim(), retention_days }),
          refresh,
        )
      }}
    >
      <p>
        Future investigations of this asset may use the reviewed measurement count, procedure revision
        and outcome as context. Prompts, hypotheses and attachments stay out of memory.
      </p>
      <label className="field">
        Retention in days
        <input type="number" name="days" required min={1} max={365} defaultValue={30} />
      </label>
      <label className="field">
        Reason for release
        <textarea
          data-initial-focus
          required
          minLength={8}
          maxLength={400}
          value={reason}
          onChange={(e) => update(e.target.value)}
        />
      </label>
      <ErrorBox error={action.error} />
      <Button type="submit" busy={action.busy} disabled={reason.trim().length < 8}>
        Release summary
      </Button>
    </form>
  )
}
export default function CaseActions({ task, reload }: { task: Task; reload: () => void }) {
  const [operation, setOperation] = useState<Operation>()
  const [key] = useState(requestKey)
  const action = useAction()
  const { user } = useAuth()
  const workspace = useWorkspace()
  const owner = task.created_by === user.principal_id
  const active = isRunning(task)
  const canRevise =
    owner && !task.redacted && ['NEEDS_INPUT', 'NEEDS_REVIEW', 'FAILED', 'EXPIRED'].includes(task.status)
  const pending = task.status === 'AWAITING_APPROVAL'
  const receipt = task.result?.simulated_maintenance_execution
  const close = () => {
    if (!action.busy) {
      setOperation(undefined)
      action.reset()
    }
  }
  const refresh = () => {
    setOperation(undefined)
    reload()
    workspace.refresh()
  }
  return (
    <>
      {task.result && !task.redacted && (
        <a className="btn muted" href={getApiBaseUrl() + '/tasks/' + task.task_id + '/bundle'} download>
          <Download size={17} />
          Export case
        </a>
      )}
      {!task.redacted && !active && !has(user, 'auditor') && (
        <Button kind="muted" onClick={() => setOperation('feedback')}>
          <MessageSquarePlus size={17} />
          Feedback
        </Button>
      )}
      {receipt?.approved_by === user.principal_id &&
        !task.memory_id &&
        task.classification === 'INTERNAL' &&
        has(user, 'supervisor') && (
          <Button kind="primary" onClick={() => setOperation('publish')}>
            <BookPlus size={17} />
            Release summary
          </Button>
        )}
      {(owner || has(user, 'runtime_admin')) && (active || pending) && (
        <Button kind="danger" onClick={() => setOperation('cancel')}>
          <XCircle size={16} />
          Cancel
        </Button>
      )}
      {canRevise && (
        <Link href={'/app/tasks/new?revise=' + encodeURIComponent(task.task_id)} className="btn primary">
          <PencilLine size={16} />
          Revise request
        </Link>
      )}
      {owner && !task.redacted && !active && !pending && task.status !== 'BLOCKED_POLICY' && (
        <Button kind={canRevise ? 'muted' : 'primary'} onClick={() => setOperation('rerun')}>
          <RotateCcw size={16} />
          Run again
        </Button>
      )}
      {operation && (
        <Dialog title={titles[operation]} onClose={close}>
          {operation === 'feedback' && <Feedback task={task} onClose={close} />}
          {operation === 'publish' && <Publish task={task} refresh={refresh} />}
          {operation === 'cancel' && (
            <>
              <p>
                Cancel “{task.title}” and withdraw any pending approval? The existing trace will remain
                available.
              </p>
              <ErrorBox error={action.error} />
              <div className="actions">
                <Button kind="muted" onClick={close}>
                  Keep investigation
                </Button>
                <Button
                  kind="danger"
                  busy={action.busy}
                  onClick={() =>
                    void action.run(() => post('/tasks/' + task.task_id + '/cancel'), refresh)
                  }
                >
                  Cancel investigation
                </Button>
              </div>
            </>
          )}
          {operation === 'rerun' && (
            <>
              <p>
                Reuse this request and its attachments with current permissions, agent versions and
                routing. The new investigation will have a separate trace.
              </p>
              <ErrorBox error={action.error} />
              <Button
                busy={action.busy}
                onClick={() =>
                  void action.run(
                    () => post<Accepted>('/tasks/' + task.task_id + '/run', {}, key),
                    (next) => {
                      workspace.refresh()
                      go(taskLink(next.task_id))
                    },
                  )
                }
              >
                Run attempt {task.attempt + 1}
              </Button>
            </>
          )}
        </Dialog>
      )}
    </>
  )
}
