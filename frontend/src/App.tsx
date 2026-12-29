import { Component, Suspense, lazy, type ReactNode } from 'react'
import { Compass, RefreshCcw } from 'lucide-react'
import { AuthBoundary, useAuth } from './features/auth/AuthContext'
import { AppShell } from './components/layout/AppShell'
import { Button, Empty, Jump, Loading, Panel } from './components/ui'
import { canInvestigate, has, useLocation } from './components/navigation'
import { workflowType } from './features/workflows'
import Overview, { Investigations } from './features/Overview'

const Audit = lazy(() => import('./features/Audit'))
const Governance = lazy(() => import('./features/governance/Governance'))
const Evolution = lazy(() => import('./features/evolution/Evolution'))
const Approvals = lazy(() => import('./features/Approvals'))
const Agents = lazy(() => import('./features/Agents'))
const Highways = lazy(() => import('./features/highways/Highways'))
const Investigation = lazy(() => import('./features/Investigation'))
const CaseReport = lazy(() => import('./features/CaseReport'))
const Intake = lazy(() => import('./features/Intake'))

class PageBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    return this.state.failed ? (
      <Panel>
        <Empty
          icon={RefreshCcw}
          title="This view could not be loaded"
          action={<Button onClick={() => location.reload()}>Reload workspace</Button>}
        >
          Your saved records remain on the server.
        </Empty>
      </Panel>
    ) : (
      this.props.children
    )
  }
}

function Workbench() {
  const route = useLocation()
  const { user } = useAuth()
  const { section, id, params } = route
  function page() {
    switch (section) {
      case 'workbench':
        return <Overview />
      case 'audit':
        return <Audit params={params} />
      case 'governance':
        return <Governance params={params} />
      case 'evolution':
        if (has(user, 'runtime_admin')) return <Evolution params={params} />
        break
      case 'approvals':
        return <Approvals params={params} />
      case 'agents':
        return <Agents />
      case 'highways':
        return <Highways params={params} />
      case 'tasks':
        if (!id) return <Investigations workflowFilter={workflowType(params.get('type'))} />
        if (id === 'new' && canInvestigate(user))
          return (
            <Intake revision={params.get('revise')} initialPurpose={workflowType(params.get('type'))} />
          )
        if (/^tsk_[a-z0-9-]+$/i.test(id)) {
          return params.get('view') === 'report' ? <CaseReport id={id} /> : <Investigation id={id} />
        }
        break
    }
    return (
      <Panel>
        <Empty
          icon={Compass}
          title="Page unavailable"
          action={<Jump href="/app/workbench">Return to overview</Jump>}
        >
          Check the address or choose a workspace page available to your identity.
        </Empty>
      </Panel>
    )
  }
  return (
    <AppShell location={route}>
      <PageBoundary key={section + '/' + (id || '')}>
        <Suspense fallback={<Loading />}>{page()}</Suspense>
      </PageBoundary>
    </AppShell>
  )
}
export default function App() {
  return (
    <AuthBoundary>
      <Workbench />
    </AuthBoundary>
  )
}
