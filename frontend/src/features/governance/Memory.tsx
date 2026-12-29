import { useState } from 'react'
import { BookOpenCheck, CircleOff } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { post, useAction, useQuery } from '../../api/runtime'
import { has, taskLink } from '../../components/navigation'
import {
  Badge,
  Button,
  Clipboard,
  Dialog,
  Empty,
  ErrorBox,
  Jump,
  Meta,
  Notice,
  Panel,
  QueryView,
  when,
} from '../../components/ui'

interface Summary {
  memory_id: string
  task_id: string
  trace_id: string
  owner: string
  classification: string
  project: string
  asset_id: string
  created_at: string
  summary: string
  evidence_ids: string[]
  expires_at: string
}
export default function Memory() {
  const { user } = useAuth()
  const available = useQuery<Summary[]>('/memory', { poll: 30000 })
  const [record, setRecord] = useState<Summary>()
  const [reason, write] = useState('')
  const action = useAction()
  return (
    <>
      <Notice tone="info">
        Only an approving supervisor can release a bounded summary for reuse. A recalled case provides
        context for the same asset. It cannot replace current evidence.
      </Notice>
      <QueryView query={available}>
        {(rows) =>
          rows.length ? (
            <div className="split">
              {rows.map((r) => (
                <Panel
                  key={r.memory_id}
                  title={r.asset_id}
                  action={
                    <Badge tone="success" icon={BookOpenCheck}>
                      Approved
                    </Badge>
                  }
                >
                  <div className="stack-sm">
                    <p>{r.summary}</p>
                    <Meta
                      items={[
                        ['Released by', r.owner],
                        ['Released', when(r.created_at)],
                        ['Expires', when(r.expires_at)],
                        ['Supporting records', r.evidence_ids.length],
                        ['Memory ID', <Clipboard value={r.memory_id} />],
                      ]}
                    />
                    <div className="row between">
                      <Jump href={taskLink(r.task_id)}>Open source case</Jump>
                      {has(user, 'supervisor') && (
                        <Button
                          kind="danger"
                          className="compact"
                          onClick={() => {
                            setRecord(r)
                            write('')
                            action.reset()
                          }}
                        >
                          <CircleOff size={15} />
                          Revoke
                        </Button>
                      )}
                    </div>
                  </div>
                </Panel>
              ))}
            </div>
          ) : (
            <Panel>
              <Empty
                icon={BookOpenCheck}
                title="No approved summaries in your scope"
                action={<Jump href="/app/approvals">View approvals</Jump>}
              >
                An approved case can be released from its investigation page by the supervisor who
                reviewed it.
              </Empty>
            </Panel>
          )
        }
      </QueryView>
      {record && (
        <Dialog title="Withdraw this summary?" onClose={() => !action.busy && setRecord(undefined)}>
          <p>{record.summary}</p>
          <Notice tone="attention">
            This stops future recall and invalidates pending submissions that depend on this summary. The
            original investigation and audit events remain available.
          </Notice>
          <label className="field">
            Reason for revocation
            <textarea
              minLength={8}
              maxLength={400}
              value={reason}
              data-initial-focus
              onChange={(e) => write(e.target.value)}
            />
          </label>
          <ErrorBox error={action.error} />
          <div className="actions">
            <Button kind="muted" disabled={action.busy} onClick={() => setRecord(undefined)}>
              Back
            </Button>
            <Button
              kind="danger"
              disabled={reason.trim().length < 8}
              busy={action.busy}
              onClick={() =>
                void action.run(
                  () => post('/memory/' + record.memory_id + '/revoke', { reason: reason.trim() }),
                  () => {
                    setRecord(undefined)
                    available.reload()
                  },
                )
              }
            >
              Revoke summary
            </Button>
          </div>
        </Dialog>
      )}
    </>
  )
}
