import {
  createContext,
  useContext,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import {
  Activity,
  ArrowRight,
  BookOpenCheck,
  Building2,
  ChevronDown,
  ChevronRight,
  CircleCheckBig,
  FileSearch,
  FlaskConical,
  Fingerprint,
  LayoutGrid,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Search,
  ShieldCheck,
  Users,
  Waypoints,
  type LucideIcon,
} from 'lucide-react'
import { useAuth } from '../../features/auth/AuthContext'
import { Avatar, LoginForm } from '../../features/auth/LoginPage'
import type { Approval, Identity, Runtime, Task } from '../../api/domain'
import { useAction, useQuery, type Query } from '../../api/runtime'
import { Brand, Button, Dialog, Empty, ErrorBox, Meta, QueryView, Status } from '../ui'
import { Link, canInvestigate, go, has, isRunning, label, taskLink, useLocation } from '../navigation'
import './shell.css'

interface WorkspaceState {
  tasks: Query<Task[]>
  approvals: Query<Approval[]>
  runtime: Query<Runtime>
  refresh: () => void
  showRuntime: () => void
  switchAccount: () => void
}
const Workspace = createContext<WorkspaceState | null>(null)
export const useWorkspace = () => useContext(Workspace)!
type Popup = 'search' | 'account' | 'navigation' | 'runtime' | 'identity'
interface Destination {
  id: string
  name: string
  group: string
  icon: LucideIcon
}
const destinations: Destination[] = [
  { id: 'workbench', name: 'Overview', group: 'Workspace', icon: LayoutGrid },
  { id: 'tasks', name: 'Investigations', group: 'Workspace', icon: FileSearch },
  { id: 'highways', name: 'Information Highways', group: 'Intelligence', icon: Waypoints },
  { id: 'agents', name: 'Agent Fleet', group: 'Intelligence', icon: Users },
  { id: 'evolution', name: 'Evolution Lab', group: 'Intelligence', icon: FlaskConical },
  { id: 'approvals', name: 'Approvals', group: 'Authority', icon: CircleCheckBig },
  { id: 'governance', name: 'Governance', group: 'Authority', icon: ShieldCheck },
  { id: 'audit', name: 'Audit Trail', group: 'Authority', icon: BookOpenCheck },
]
const pagesFor = (user: Identity) =>
  destinations.filter((page) => page.id !== 'evolution' || has(user, 'runtime_admin'))
export function RuntimeDetails({ runtime }: { runtime: Runtime }) {
  const model = runtime.model
  return (
    <div className="stack">
      <div className="row between">
        <h3>Runtime v{runtime.version}</h3>
        <Status value={runtime.status} />
      </div>
      <Meta
        items={[
          ['Provider', label(model.provider)],
          ['Model', <code>{model.model || 'Deterministic rules'}</code>],
          ['Connection', <Status value={model.status} />],
          ['Model clearance', label(model.max_classification)],
          ['Repository', runtime.repository],
          ['File storage', label(runtime.storage)],
          ['Graph version', runtime.graph_version],
          ['Code sandbox', label(runtime.sandbox)],
          ['Maintenance', label(runtime.maintenance)],
        ]}
      />
      <p className="small-note">
        Model access is configured on the server. A hosted connection marked configured is checked when
        an investigation uses it.
      </p>
    </div>
  )
}

function Navigation({ section, close }: { section: string; close: () => void }) {
  const { user } = useAuth()
  const { approvals, runtime, showRuntime } = useWorkspace()
  const pending = approvals.data?.filter((a) => a.status === 'PENDING').length || 0
  const pages = pagesFor(user)
  return (
    <>
      <Link className="rail-brand" href="/app/workbench" onClick={close} aria-label="LARA overview">
        <Brand />
      </Link>
      <nav className="navigation" aria-label="Main">
        {['Workspace', 'Intelligence', 'Authority'].map((group) => (
          <div key={group}>
            <p className="caps">{group}</p>
            {pages
              .filter((page) => page.group === group)
              .map(({ id, name, icon: Icon }) => (
                <Link
                  href={'/app/' + id}
                  key={id}
                  aria-current={id === section ? 'page' : undefined}
                  onClick={close}
                >
                  <Icon size={19} />
                  <span className="nav-label">{name}</span>
                  {id === 'approvals' && pending > 0 && (
                    <span className="pending-dot" aria-label={pending + ' pending'}>
                      {pending}
                    </span>
                  )}
                </Link>
              ))}
          </div>
        ))}
      </nav>
      <button className="rail-health" type="button" onClick={showRuntime} title="Runtime details">
        <Activity size={19} />
        <span>
          <strong>
            Runtime {runtime.data && <span className="rail-version">v{runtime.data.version}</span>}
          </strong>
          <small>
            <i data-ready={runtime.data?.status === 'ready'} />
            {runtime.error ? 'Unavailable' : runtime.data ? label(runtime.data.status) : 'Connecting'}
          </small>
        </span>
        <ChevronRight size={16} />
      </button>
      <div className="tenant" title={user.tenant_id}>
        <Building2 size={16} />
        <span>{user.tenant_id}</span>
      </div>
    </>
  )
}
function SearchPanel({ onClose }: { onClose: () => void }) {
  const { user } = useAuth()
  const { tasks } = useWorkspace()
  const [term, setTerm] = useState('')
  const [index, setIndex] = useState(0)
  const list = useRef<HTMLDivElement>(null)
  const pages = pagesFor(user).map((p) => ({
    href: '/app/' + p.id,
    name: p.name,
    hint: p.group,
    icon: p.icon,
    extra: '',
  }))
  if (canInvestigate(user))
    pages.unshift({
      href: '/app/tasks/new',
      name: 'Start investigation',
      hint: 'Create',
      icon: Plus,
      extra: '',
    })
  const result = [
    ...pages,
    ...(tasks.data ?? []).map((t) => ({
      href: taskLink(t.task_id),
      name: t.title,
      hint: [t.incident_id || t.inspection_id, 'Attempt ' + t.attempt, label(t.status)]
        .filter(Boolean)
        .join(' · '),
      icon: FileSearch,
      extra: [t.task_id, t.asset_id, t.trace_id, t.incident_id, t.inspection_id, t.owner_name].join(' '),
    })),
  ]
    .filter((x) => [x.name, x.hint, x.extra].join(' ').toLowerCase().includes(term.trim().toLowerCase()))
    .slice(0, 30)
  function choose(href: string) {
    onClose()
    go(href)
  }
  function move(value: number) {
    const next = (value + result.length) % result.length
    setIndex(next)
    list.current?.children[next]?.scrollIntoView({ block: 'nearest' })
  }
  return (
    <Dialog title="Search workspace" onClose={onClose} className="search-modal">
      <input
        aria-label="Search pages and investigations"
        placeholder="Find a page, asset, case or trace…"
        data-initial-focus
        value={term}
        onChange={(e) => {
          setTerm(e.target.value)
          setIndex(0)
        }}
        onKeyDown={(e) => {
          if (!result.length) return
          if (e.key === 'Enter') {
            e.preventDefault()
            choose((result[index] || result[0]).href)
          }
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault()
            move(index + (e.key === 'ArrowDown' ? 1 : -1))
          }
        }}
      />
      <div className="search-results" ref={list}>
        {result.map(({ href, name, icon: Icon, hint }, i) => (
          <button key={href} className={i === index ? 'selected' : ''} onClick={() => choose(href)}>
            <Icon size={18} />
            <span>
              {name}
              <small>{hint}</small>
            </span>
            <ArrowRight size={15} />
          </button>
        ))}
        {!result.length && (
          <Empty title="No matches" icon={Search}>
            Try a page name or an investigation ID.
          </Empty>
        )}
      </div>
      <ErrorBox error={tasks.error} retry={tasks.reload} />
    </Dialog>
  )
}

const railKey = 'lara:compact-navigation'

function compactPreference() {
  try {
    return localStorage.getItem(railKey) === 'true'
  } catch {
    return false
  }
}

export function AppShell({
  children,
  location: route,
}: {
  children: ReactNode
  location: ReturnType<typeof useLocation>
}) {
  const { user, signIn, signOut } = useAuth()
  const tasks = useQuery<Task[]>('/tasks', { poll: (rows) => (rows.some(isRunning) ? 3000 : 30000) })
  const runtime = useQuery<Runtime>('/health/runtime', { poll: 60000 })
  const approvals = useQuery<Approval[]>('/approvals', { poll: 30000 })
  const [popup, setPopup] = useState<Popup>()
  const shortcut = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘ K' : 'Ctrl K'
  const [compact, setCompact] = useState(compactPreference)
  function toggleRail() {
    setCompact(!compact)
    try {
      localStorage.setItem(railKey, String(!compact))
    } catch {
      // Navigation remains usable when browser storage is unavailable.
    }
  }
  const title =
    route.section === 'tasks' && route.id && route.params.get('view') === 'report'
      ? 'Case report'
      : (destinations.find((p) => p.id === route.section)?.name ?? 'Page unavailable')
  const logout = useAction()
  const main = useRef<HTMLElement>(null)
  const showRuntime = () => setPopup('runtime')
  const switchAccount = () => setPopup('identity')
  const close = () => setPopup(undefined)
  const refresh = () => {
    tasks.reload()
    approvals.reload()
    runtime.reload()
  }
  useEffect(() => {
    const keys = (event: KeyboardEvent) => {
      if (
        (event.ctrlKey || event.metaKey) &&
        event.key.toLowerCase() === 'k' &&
        !document.querySelector('dialog[open]:not(.search-modal)')
      ) {
        event.preventDefault()
        setPopup((open) => (open === 'search' ? undefined : 'search'))
      }
    }
    window.addEventListener('keydown', keys)
    return () => window.removeEventListener('keydown', keys)
  }, [])
  // Finish route focus and dismiss the old page's dialog before the new controls are interactive.
  useLayoutEffect(() => {
    document.title = title + ' · LARA'
    close()
    main.current?.focus({ preventScroll: true })
    window.scrollTo({ top: 0 })
  }, [route.section, route.id, title])
  return (
    <Workspace.Provider value={{ tasks, runtime, approvals, refresh, showRuntime, switchAccount }}>
      <a href="#content" className="skip">
        Skip to workspace
      </a>
      <aside id="workspace-navigation" className="rail" data-compact={compact}>
        <Navigation section={route.section} close={close} />
      </aside>
      <div className="workspace">
        <header className="topbar">
          <button
            type="button"
            aria-label="Open navigation"
            className="icon-btn mobile-menu"
            onClick={() => setPopup('navigation')}
          >
            <Menu size={22} />
          </button>
          <Link href="/app/workbench" className="compact-brand">
            <Brand />
          </Link>
          <div className="location">
            <button
              type="button"
              className="icon-btn rail-toggle"
              aria-expanded={!compact}
              aria-controls="workspace-navigation"
              aria-label={compact ? 'Expand navigation' : 'Collapse navigation'}
              title={compact ? 'Expand navigation' : 'Collapse navigation'}
              onClick={toggleRail}
            >
              {compact ? <PanelLeftOpen size={19} /> : <PanelLeftClose size={19} />}
            </button>
            <Link href="/app/workbench">Workbench</Link>
            <ChevronRight size={14} />
            <strong>{title}</strong>
          </div>
          <div className="tools">
            {(user.synthetic || runtime.data?.demo) && (
              <>
                <span className="demo-label">Synthetic demo</span>
                <span className="demo-label demo-short" title="Synthetic demo">
                  Demo
                </span>
              </>
            )}
            <button
              className="search-trigger"
              aria-label={'Search workspace ' + shortcut}
              aria-keyshortcuts="Control+k Meta+k"
              onClick={() => setPopup('search')}
            >
              <Search size={17} />
              <span>Search workspace</span>
              <kbd>{shortcut}</kbd>
            </button>
            <button
              type="button"
              className="account"
              aria-label={'Account · ' + user.display_name + ' ' + label(user.roles[0])}
              onClick={() => setPopup('account')}
            >
              <Avatar user={user} />
              <span>
                <strong>{user.display_name}</strong>
                <small>{label(user.roles[0])}</small>
              </span>
              <ChevronDown size={16} />
            </button>
          </div>
        </header>
        <main className="content" id="content" ref={main} tabIndex={-1}>
          {children}
        </main>
      </div>
      {popup === 'navigation' && (
        <Dialog title="Menu" onClose={close} className="drawer">
          <Navigation section={route.section} close={close} />
        </Dialog>
      )}
      {popup === 'runtime' && (
        <Dialog title="Runtime details" onClose={close}>
          <QueryView query={runtime}>{(value) => <RuntimeDetails runtime={value} />}</QueryView>
          <Button kind="muted" onClick={runtime.reload}>
            Refresh status
          </Button>
        </Dialog>
      )}
      {popup === 'search' && <SearchPanel onClose={close} />}
      {popup === 'identity' && (
        <Dialog title="Switch identity" onClose={close}>
          <LoginForm current={user} onSuccess={signIn} />
        </Dialog>
      )}
      {popup === 'account' && (
        <Dialog title="Your account" onClose={close}>
          <div className="row">
            <Avatar user={user} />
            <div>
              <h3>{user.display_name}</h3>
              <code>{user.principal_id}</code>
            </div>
          </div>
          <Meta
            items={[
              ['Workspace', user.tenant_id],
              ['Role', user.roles.map(label).join(', ')],
              ['Department', label(user.attributes.department)],
              ['Project', user.attributes.project],
              ['Clearance', label(user.attributes.clearance)],
            ]}
          />
          <ErrorBox error={logout.error} />
          <div className="actions">
            {user.synthetic && (
              <Button kind="muted" onClick={switchAccount}>
                <Fingerprint size={17} />
                Switch identity
              </Button>
            )}
            <Button busy={logout.busy} kind="ink" onClick={() => void logout.run(signOut)}>
              <LogOut size={17} />
              Sign out
            </Button>
          </div>
        </Dialog>
      )}
    </Workspace.Provider>
  )
}
