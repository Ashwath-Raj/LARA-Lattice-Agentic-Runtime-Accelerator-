import { useState } from 'react'
import { ArrowRight, Fingerprint, Scale, ShieldCheck } from 'lucide-react'
import { post, useAction, useQuery } from '../../api/runtime'
import type { AuditEvent, Identity } from '../../api/domain'
import { useAuth } from '../auth/AuthContext'
import { has, label } from '../../components/navigation'
import {
  Badge,
  Button,
  Clipboard,
  ErrorBox,
  Jump,
  Meta,
  Notice,
  Panel,
  QueryView,
  Status,
  when,
} from '../../components/ui'
import { Avatar } from '../auth/LoginPage'

const actions = [
  ['Read incident log', 'source.read', 'source:incident-log', 'incident_investigation'],
  ['Read inspection record', 'source.read', 'source:inspection-register', 'inspection_maintenance'],
  ['Read current procedure', 'source.read', 'source:sop-current', 'incident_investigation'],
  ['Open investigation', 'task.create', 'task:root', 'incident_investigation'],
  [
    'Request maintenance',
    'maintenance_request.create_simulated',
    'tool:maintenance-request',
    'incident_investigation',
  ],
  ['Read audit trail', 'audit.read', 'audit', 'audit'],
  ['Promote a version', 'evolution.promote', 'agent:research', 'evolution'],
  ['Control equipment', 'equipment.control', 'tool:equipment-control', 'incident_investigation'],
]
interface Decision {
  decision: string
  policy_id: string
  reason_code: string
  evaluated_at: string
  decision_id: string
}

export function Policy({ accounts }: { accounts: Identity[] }) {
  const { user } = useAuth()
  const [subject, setSubject] = useState(user.principal_id)
  const [resource, setResource] = useState(actions[0][2])
  const [action, setAction] = useState(actions[0][1])
  const [purpose, setPurpose] = useState(actions[0][3])
  const [result, save] = useState<{ decision: Decision; scope: string }>()
  const submit = useAction()
  const history = useQuery<AuditEvent[]>('/governance/decisions')
  function scenario(key: string) {
    if (!key) return
    const item = actions.find((row) => row[0] === key)
    if (!item) return
    setAction(item[1])
    setResource(item[2])
    setPurpose(item[3])
    save(undefined)
  }
  const selected = actions.find((row) => row[1] === action && row[2] === resource && row[3] === purpose)
  const input = {
    principal_id: subject,
    action: action.trim(),
    resource_id: resource.trim(),
    purpose: purpose.trim(),
  }
  const scope = JSON.stringify(input)
  const current = result?.scope === scope ? result.decision : undefined
  return (
    <>
      <div className="columns governance-grid">
        <Panel title="Policy simulator" action={<Scale size={19} />}>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault()
              save(undefined)
              void submit.run(
                () => post<Decision>('/policies/evaluate', input),
                (decision) => {
                  save({ decision, scope })
                  history.reload()
                },
              )
            }}
          >
            <p className="small-note">
              Check a policy decision without reading a source or executing an action. Each check is
              logged.
            </p>
            <fieldset disabled={submit.busy} className="stack-sm">
              <label className="field">
                Identity
                <select
                  disabled={!has(user, 'runtime_admin')}
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                >
                  {accounts.map((p) => (
                    <option key={p.principal_id} value={p.principal_id} disabled={p.disabled}>
                      {p.display_name} · {p.disabled ? 'Access disabled' : p.roles.map(label).join(', ')}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                Example
                <select value={selected?.[0] || ''} onChange={(e) => scenario(e.target.value)}>
                  <option value="" disabled>
                    Custom action
                  </option>
                  {actions.map((row) => (
                    <option key={row[0]}>{row[0]}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                Action
                <input
                  value={action}
                  onChange={(e) => setAction(e.target.value)}
                  required
                  maxLength={80}
                  spellCheck={false}
                />
              </label>
              <label className="field">
                Resource ID
                <input
                  value={resource}
                  onChange={(e) => setResource(e.target.value)}
                  required
                  maxLength={140}
                  spellCheck={false}
                />
              </label>
              <label className="field">
                Purpose
                <input
                  value={purpose}
                  onChange={(e) => setPurpose(e.target.value)}
                  required
                  maxLength={80}
                  spellCheck={false}
                />
              </label>
            </fieldset>
            <ErrorBox error={submit.error} />
            <Button type="submit" busy={submit.busy}>
              Evaluate policy
              <ArrowRight size={17} />
            </Button>
          </form>
        </Panel>
        <div className="stack">
          <Panel title="Decision">
            <div aria-live="polite">
              {current ? (
                <div className="stack-sm">
                  <Status value={current.decision} />
                  <strong>{label(current.reason_code)}</strong>
                  <Meta
                    items={[
                      ['Policy', current.policy_id],
                      ['Evaluated', when(current.evaluated_at)],
                      ['Reason code', <code>{current.reason_code}</code>],
                      ['Decision ID', <Clipboard value={current.decision_id} />],
                    ]}
                  />
                </div>
              ) : (
                <p className="small-note">
                  {submit.busy
                    ? 'Evaluating the current request…'
                    : 'Select a scenario or enter a resource, then evaluate the policy to see the reason and decision ID.'}
                </p>
              )}
            </div>
          </Panel>
          <Panel title="Subject attributes">
            <AccountInfo user={accounts.find((row) => row.principal_id === subject) || user} />
          </Panel>
          <Notice tone="policy">
            An allowed simulation grants no execution rights. The runtime checks the full task context
            again before any operation.
          </Notice>
        </div>
      </div>
      <Panel title="Recent policy decisions" action={<Jump href="/app/audit">Audit trail</Jump>}>
        <QueryView query={history}>
          {(rows) =>
            rows.length ? (
              <div className="policy-rows">
                {rows.slice(0, 8).map((row) => (
                  <div key={row.event_id}>
                    <Status value={row.policy_decision || 'UNKNOWN'} />
                    <div>
                      <strong>{label(row.event_type)}</strong>
                      <small>
                        {row.action} · {row.principal_id}
                      </small>
                    </div>
                    <span>{row.reason_code ? label(row.reason_code) : row.resource_id || '—'}</span>
                    <time>{when(row.timestamp)}</time>
                  </div>
                ))}
              </div>
            ) : (
              <p className="small-note">No decisions recorded in this scope.</p>
            )
          }
        </QueryView>
      </Panel>
    </>
  )
}

export function AccountInfo({ user }: { user: Identity }) {
  return (
    <div className="stack-sm">
      <div className="row">
        <Avatar user={user} />
        <div>
          <h3>{user.display_name}</h3>
          <code>{user.principal_id}</code>
          {user.disabled && (
            <div>
              <Badge>Access disabled</Badge>
            </div>
          )}
        </div>
      </div>
      <Meta
        items={[
          ['Roles', user.roles.map(label).join(', ')],
          ['Workspace', user.tenant_id],
          ['Project', user.attributes.project],
          ['Department', label(user.attributes.department)],
          ['Clearance', label(user.attributes.clearance)],
          ['Employment', label(user.attributes.employment_status)],
        ]}
      />
    </div>
  )
}
export function Identities({ accounts }: { accounts: Identity[] }) {
  const { user } = useAuth()
  const permissions = useQuery<Record<string, string[]>>('/governance/permissions')
  return (
    <>
      <Panel
        title={has(user, 'runtime_admin') ? 'Workspace identities' : 'Your identity'}
        action={<Fingerprint size={19} />}
      >
        <div className="identity-grid">
          {accounts.map((row) => (
            <AccountInfo key={row.principal_id} user={row} />
          ))}
        </div>
      </Panel>
      <Panel title="Your role permissions" action={<ShieldCheck size={19} />}>
        <QueryView query={permissions}>
          {(data) => (
            <div className="stack">
              {Object.entries(data).map(([role, grants]) => (
                <div key={role} className="stack-sm">
                  <strong>{label(role)}</strong>
                  <div className="row">
                    {grants.map((grant) => (
                      <Badge key={grant} tone="violet">
                        {grant}
                      </Badge>
                    ))}
                  </div>
                </div>
              ))}
              <p className="small-note">
                An individual resource may also require a matching team, active employment, sufficient
                clearance and an approved purpose.
              </p>
            </div>
          )}
        </QueryView>
      </Panel>
    </>
  )
}
