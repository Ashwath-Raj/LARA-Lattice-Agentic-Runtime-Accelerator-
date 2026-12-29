import { useState } from 'react'
import { Power, Waypoints } from 'lucide-react'
import type { HighwayNode, HighwayEdge } from '../../api/domain'
import { useWorkspace } from '../../components/layout/AppShell'
import { post, useAction, useQuery } from '../../api/runtime'
import { label } from '../../components/navigation'
import {
  Badge,
  Button,
  Dialog,
  ErrorBox,
  Notice,
  Panel,
  QueryView,
  Segments,
  Status,
} from '../../components/ui'

interface Catalogue {
  version: number
  nodes: (HighwayNode & { enabled: boolean })[]
  edges: (HighwayEdge & { enabled: boolean })[]
}
interface Change {
  id: string
  enabled: boolean
  name: string
  version: number
  kind: 'nodes' | 'edges'
}
export default function Availability() {
  const { refresh } = useWorkspace()
  const query = useQuery<Catalogue>('/graph/catalogue')
  const [kind, setKind] = useState<'nodes' | 'edges'>('nodes')
  const [change, choose] = useState<Change>()
  const [reason, write] = useState('')
  const [updated, notify] = useState<number>()
  const mutation = useAction()
  function submit(record: Change) {
    const path = '/graph/' + record.kind + '/' + encodeURIComponent(record.id) + '/availability'
    void mutation.run(
      () =>
        post<{ version: number }>(path, {
          graph_version: record.version,
          enabled: !record.enabled,
          reason: reason.trim(),
        }),
      (value) => {
        notify(value.version)
        choose(undefined)
        query.reload()
        refresh()
      },
    )
  }
  return (
    <QueryView query={query}>
      {(data) => {
        const name = (key: string) => data.nodes.find((n) => n.node_id === key)?.label || label(key)
        const rows =
          kind === 'nodes'
            ? data.nodes.map((n) => ({
                id: n.node_id,
                name: n.label,
                enabled: n.enabled,
                type: label(n.type),
              }))
            : data.edges.map((e) => ({
                id: e.edge_id,
                name: name(e.source) + ' → ' + name(e.target),
                enabled: e.enabled,
                type: label(e.edge_type),
              }))
        return (
          <div className="stack">
            <Notice tone="attention">
              Availability changes create a new graph version. Pending drafts from earlier versions must
              be investigated again before submission. Role and clearance rules stay in effect.
            </Notice>
            {updated && <Notice tone="success">Graph version {updated} saved.</Notice>}
            <Panel
              title="Graph availability"
              action={
                <Badge tone="info" icon={Waypoints}>
                  Version {data.version}
                </Badge>
              }
            >
              <Segments<'nodes' | 'edges'>
                name="Resource type"
                value={kind}
                onChange={setKind}
                items={[
                  ['nodes', 'Nodes'],
                  ['edges', 'Connections'],
                ]}
              />
              <div className="availability">
                {rows.map((r) => (
                  <div key={r.id}>
                    <div>
                      <strong>{r.name}</strong>
                      <small>
                        {r.type} · {r.id}
                      </small>
                    </div>
                    <Status value={r.enabled ? 'ACTIVE' : 'DISABLED'} />
                    <Button
                      kind="muted"
                      className="compact"
                      aria-label={(r.enabled ? 'Disable ' : 'Enable ') + r.name}
                      onClick={() => {
                        choose({ ...r, kind, version: data.version })
                        write('')
                        mutation.reset()
                      }}
                    >
                      <Power size={15} />
                      {r.enabled ? 'Disable' : 'Enable'}
                    </Button>
                  </div>
                ))}
                {!rows.length && <p className="small-note">No configurable records.</p>}
              </div>
            </Panel>
            {change && (
              <Dialog
                title={change.enabled ? 'Disable this resource?' : 'Enable this resource?'}
                onClose={() => !mutation.busy && choose(undefined)}
              >
                <p>{change.name}</p>
                <code>
                  {change.id} · Graph v{change.version}
                </code>
                <Notice tone="attention">
                  This affects the entire workspace. In-progress investigations and pending approvals may
                  require a fresh run.
                </Notice>
                <label className="field">
                  Reason for the change
                  <textarea
                    required
                    minLength={8}
                    maxLength={300}
                    value={reason}
                    data-initial-focus
                    onChange={(e) => write(e.target.value)}
                  />
                  <small>At least 8 characters. This reason is recorded in the audit trail.</small>
                </label>
                <ErrorBox
                  error={mutation.error}
                  retry={
                    mutation.error
                      ? () => {
                          choose(undefined)
                          query.reload()
                        }
                      : undefined
                  }
                />
                <div className="actions">
                  <Button kind="muted" disabled={mutation.busy} onClick={() => choose(undefined)}>
                    Back
                  </Button>
                  <Button
                    disabled={reason.trim().length < 8}
                    busy={mutation.busy}
                    kind={change.enabled ? 'danger' : 'primary'}
                    onClick={() => submit(change)}
                  >
                    {change.enabled ? 'Disable resource' : 'Enable resource'}
                  </Button>
                </div>
              </Dialog>
            )}
          </div>
        )
      }}
    </QueryView>
  )
}
