import { useId, useRef, useState, type CSSProperties } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  BookOpenCheck,
  Brain,
  Calculator,
  Database,
  FileSearch,
  Focus,
  List,
  Minus,
  Network,
  Plus,
  Shapes,
  UserRoundCog,
  Waypoints,
  Wrench,
  type LucideIcon,
} from 'lucide-react'
import type { Highway, HighwayEdge, HighwayNode } from '../../api/domain'
import { label } from '../../components/navigation'
import { Badge, Clipboard, Empty, Meta, Panel, Segments, pct } from '../../components/ui'
import './graph.css'

const icons: Record<string, LucideIcon> = {
  workflow: FileSearch,
  agent: UserRoundCog,
  skill: Shapes,
  memory: Brain,
  source: Database,
  tool: Wrench,
  'tool:calculator-safe': Calculator,
  'source:sop-current': BookOpenCheck,
}
function Glyph({ node, size = 19 }: { node: HighwayNode; size?: number }) {
  const Icon = icons[node.node_id] || icons[node.type] || Network
  return <Icon size={size} />
}
type Point = { x: number; y: number; node: HighwayNode; width: number }
const height = 438
const tile = 82
// Geometry is based solely on the permitted subgraph. Its edges retain the source
// system's direction, including context flowing from a record into its consumer.
function layout(nodes: HighwayNode[]) {
  const inputs = nodes
    .filter((n) => ['source', 'memory'].includes(n.type))
    .sort(
      (a, b) => Number(a.node_id === 'source:sop-current') - Number(b.node_id === 'source:sop-current'),
    )
  const agents = nodes.filter((n) => ['workflow', 'agent'].includes(n.type))
  const tools = nodes.filter((n) => !inputs.includes(n) && !agents.includes(n))
  const width = Math.max(880, inputs.length * 165 + 28, agents.length * 210, tools.length * 164 + 28)
  const positions: Point[] = []
  function row(items: HighwayNode[], y: number, span: number, offset: number, tileWidth: number) {
    items.forEach((node, i) =>
      positions.push({
        node,
        y,
        x: width * (offset + ((i + 0.5) * span) / items.length),
        width: tileWidth,
      }),
    )
  }
  row(inputs, 61, 0.98, 0.01, 145)
  row(agents, 219, 1, 0, 148)
  row(tools, 377, tools.length < 4 ? 0.78 : 0.96, tools.length < 4 ? 0.11 : 0.02, 146)
  return { width, positions }
}
function pathFor(edge: HighwayEdge, positions: Point[], edges: HighwayEdge[]) {
  const a = positions.find((n) => n.node.node_id === edge.source)
  const b = positions.find((n) => n.node.node_id === edge.target)
  if (!a || !b) return
  if (a.y === b.y) {
    const direction = Math.sign(b.x - a.x)
    const start = a.x + (direction * a.width) / 2,
      end = b.x - direction * (b.width / 2 + 4)
    return { line: 'M' + start + ' ' + a.y + 'H' + end, x: (start + end) / 2, y: a.y - 12 }
  }
  function port(id: string, side: 'source' | 'target', row: number) {
    const connected = edges.filter(
      (e) =>
        e[side] === id &&
        positions.some(
          (p) => p.node.node_id === e[side === 'target' ? 'source' : 'target'] && p.y === row,
        ),
    )
    const peerX = (edge: HighwayEdge) =>
      positions.find((p) => p.node.node_id === edge[side === 'target' ? 'source' : 'target'])?.x || 0
    connected.sort((a, b) => peerX(a) - peerX(b))
    const index = connected.findIndex((e) => e.edge_id === edge.edge_id)
    return (index - (connected.length - 1) / 2) * Math.min(24, 110 / connected.length)
  }
  const direction = Math.sign(b.y - a.y)
  const x1 = a.x + port(edge.source, 'source', b.y),
    y1 = a.y + (direction * tile) / 2
  const x2 = b.x + port(edge.target, 'target', a.y),
    y2 = b.y - direction * (tile / 2 + 5)
  const half = (y1 + y2) / 2
  return {
    line: 'M' + x1 + ' ' + y1 + 'C' + x1 + ' ' + half + ',' + x2 + ' ' + half + ',' + x2 + ' ' + y2,
    x: (x1 + x2) / 2,
    y: half - 10,
  }
}
type GraphProps = { route: Highway; selected?: string; select: (id: string) => void }
const relationships: Record<string, string> = {
  provides_context: 'Context',
  can_delegate_to: 'Delegate',
  uses_skill: 'Uses skill',
  can_invoke: 'Invoke',
  depends_on: 'Depends on',
}
function Diagram({ route, selected, select }: GraphProps) {
  const [zoom, changeZoom] = useState(1)
  const view = useRef<HTMLDivElement>(null)
  const uid = useId().replaceAll(':', '')
  const { width, positions } = layout(route.nodes)
  const [hovered, hover] = useState('')
  const focus = hovered || selected
  const edges = [...route.edges].sort((a, b) => Number(a.selected) - Number(b.selected))
  const connections = edges.filter((e) => focus === e.source || focus === e.target)
  const connected = connections.flatMap((e) => [e.source, e.target])
  const move = (left: number, top = 0) => view.current?.scrollBy({ left, top })
  const controls = [
    { label: 'Pan left', Icon: ArrowLeft, click: () => move(-240) },
    { label: 'Pan right', Icon: ArrowRight, click: () => move(240) },
    {
      label: 'Zoom out',
      Icon: Minus,
      click: () => changeZoom((z) => Math.max(0.8, z - 0.2)),
      disabled: zoom < 0.81,
    },
    {
      label: 'Zoom in',
      Icon: Plus,
      click: () => changeZoom((z) => Math.min(1.8, z + 0.2)),
      disabled: zoom > 1.79,
    },
    {
      label: 'Reset view',
      Icon: Focus,
      click: () => {
        changeZoom(1)
        view.current?.scrollTo({ left: 0, top: 0 })
      },
    },
  ]
  return (
    <>
      <div className="graph-viewport" ref={view} tabIndex={0} aria-label="Scrollable route map">
        <div
          className="diagram"
          style={{
            width: zoom * 100 + '%',
            minWidth: width * zoom * 0.95 + 'px',
            aspectRatio: width + '/' + height,
          }}
        >
          <svg viewBox={'0 0 ' + width + ' ' + height} aria-hidden="true" className="connectors">
            <defs>
              <marker
                id={uid + 'solid'}
                viewBox="0 0 12 12"
                refX="10"
                refY="6"
                markerWidth="11"
                markerHeight="11"
                markerUnits="userSpaceOnUse"
                orient="auto"
              >
                <path d="M0,0 L12,6 L0,12 Z" fill="#00a5cf" />
              </marker>
              <marker
                id={uid + 'dashed'}
                viewBox="0 0 12 12"
                refX="10"
                refY="6"
                markerWidth="10"
                markerHeight="10"
                markerUnits="userSpaceOnUse"
                orient="auto"
              >
                <path d="M0,0 L12,6 L0,12 Z" fill="#7b807e" />
              </marker>
            </defs>
            {edges.map((edge) => {
              const path = pathFor(edge, positions, edges)
              if (!path) return null
              const active = connections.includes(edge)
              const text = relationships[edge.edge_type] || label(edge.edge_type)
              return (
                <g key={edge.edge_id} opacity={focus && !active ? 0.22 : 1}>
                  <title>
                    {label(edge.source) + ' → ' + label(edge.target) + ' · ' + label(edge.edge_type)}
                  </title>
                  <path
                    d={path.line}
                    stroke={edge.selected ? '#00b9e8' : '#7b807e'}
                    strokeWidth={edge.selected ? 5 : 2.5}
                    fill="none"
                    strokeDasharray={edge.selected ? undefined : '6 5'}
                    markerEnd={'url(#' + uid + (edge.selected ? 'solid' : 'dashed') + ')'}
                  />
                  {(edge.edge_type === 'can_delegate_to' || (active && connections.length <= 3)) && (
                    <text x={path.x} y={path.y} textAnchor="middle">
                      {text}
                    </text>
                  )}
                </g>
              )
            })}
          </svg>
          {positions.map(({ x, y, node, width: w }) => {
            const dim = focus && node.node_id !== focus && !connected.includes(node.node_id)
            return (
              <button
                type="button"
                className={
                  'graph-node ' + node.type + (node.selected ? '' : ' alternate') + (dim ? ' dim' : '')
                }
                key={node.node_id}
                aria-pressed={selected === node.node_id}
                aria-label={node.label + ' · ' + label(node.type)}
                style={
                  {
                    left: (x / width) * 100 + '%',
                    top: (y / height) * 100 + '%',
                    width: (w / width) * 100 + '%',
                    height: (tile / height) * 100 + '%',
                  } as CSSProperties
                }
                onMouseEnter={() => hover(node.node_id)}
                onMouseLeave={() => hover('')}
                onClick={() => select(node.node_id)}
              >
                <Glyph node={node} />
                <span>{node.label}</span>
              </button>
            )
          })}
        </div>
      </div>
      <div className="graph-footer">
        <div className="row legend">
          <span>Selected path</span>
          <span>Alternative</span>
        </div>
        <div className="row graph-controls">
          {controls.map(({ Icon, click, disabled, label: name }) => (
            <button
              className="icon-btn"
              key={name}
              type="button"
              title={name}
              aria-label={name}
              onClick={click}
              disabled={disabled}
            >
              <Icon size={16} />
            </button>
          ))}
        </div>
      </div>
    </>
  )
}
function EdgeList({
  route,
  edges = route.edges,
  select,
}: {
  route: Highway
  edges?: HighwayEdge[]
  select: (key: string) => void
}) {
  const name = (id: string) => route.nodes.find((n) => n.node_id === id)?.label
  return (
    <div className="edge-list">
      {edges.map((edge) => (
        <div key={edge.edge_id}>
          <button onClick={() => select(edge.source)}>{name(edge.source)}</button>
          <span>
            <ArrowRight size={15} />
            {label(edge.edge_type)}
          </span>
          <button onClick={() => select(edge.target)}>{name(edge.target)}</button>
          <Badge tone={edge.selected ? 'info' : 'neutral'}>
            {edge.selected ? 'Selected' : 'Alternative'}
          </Badge>
        </div>
      ))}
    </div>
  )
}
function Inspector({
  route,
  node,
  select,
}: {
  route: Highway
  node: HighwayNode
  select: (key: string) => void
}) {
  const edges = route.edges.filter((e) => e.source === node.node_id || e.target === node.node_id)
  return (
    <section className="node-inspector" aria-label="Selected node details" aria-live="polite">
      <div className="row between">
        <div className="row">
          <Glyph node={node} />
          <h3>{node.label}</h3>
          <Badge tone="violet">{label(node.type)}</Badge>
        </div>
        <button className="jump" onClick={() => select('')}>
          Clear selection
        </button>
      </div>
      <div className="split">
        <div className="stack-sm">
          <Meta
            items={[
              ['Node ID', <code>{node.node_id}</code>],
              ['Access', node.policy_id],
              ['Decision', <Clipboard value={node.decision_id} />],
              ['Classification', label(node.classification)],
              ['Trust', pct(node.trust_score)],
              ...(node.revision
                ? ([
                    ['Revision', node.revision],
                    ['Effective', node.effective_date],
                  ] as [string, string][])
                : []),
            ]}
          />
          <div className="row">
            {node.capabilities.map((cap) => (
              <Badge key={cap}>{label(cap)}</Badge>
            ))}
          </div>
        </div>
        <EdgeList route={route} edges={edges} select={select} />
      </div>
    </section>
  )
}
export default function Graph({ route }: { route: Highway }) {
  const [mode, show] = useState<'graph' | 'list'>(() =>
    window.matchMedia?.('(max-width: 720px)').matches ? 'list' : 'graph',
  )
  const [selected, select] = useState('')
  const node = route.nodes.find((n) => n.node_id === selected)
  const choose = (key: string) => select((current) => (current === key ? '' : key))
  return (
    <Panel
      className="graph-panel"
      title="Route map"
      action={
        <Segments<'graph' | 'list'>
          name="Route view"
          value={mode}
          onChange={show}
          items={[
            [
              'graph',
              <>
                <Waypoints size={16} />
                Graph
              </>,
            ],
            [
              'list',
              <>
                <List size={16} />
                List
              </>,
            ],
          ]}
        />
      }
    >
      {!route.nodes.length ? (
        <Empty icon={Network} title="No permitted path">
          This identity or request has no accessible workflow.
        </Empty>
      ) : (
        <>
          {mode === 'graph' ? (
            <Diagram route={route} selected={selected} select={choose} />
          ) : (
            <EdgeList route={route} select={choose} />
          )}
          {node ? (
            <Inspector route={route} node={node} select={choose} />
          ) : (
            <p className="graph-caption">
              Select a node to see its permissions, capabilities and connections.
            </p>
          )}
        </>
      )}
    </Panel>
  )
}
