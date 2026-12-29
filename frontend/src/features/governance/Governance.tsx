import { useAuth } from '../auth/AuthContext'
import type { Identity } from '../../api/domain'
import { useQuery } from '../../api/runtime'
import { go, has } from '../../components/navigation'
import { ErrorBox, PageTitle, Segments } from '../../components/ui'
import { Identities, Policy } from './Policy'
import Availability from './Availability'
import Memory from './Memory'
import './governance.css'

type Section = 'policy' | 'accounts' | 'memory' | 'availability'
export default function Governance({ params }: { params: URLSearchParams }) {
  const { user } = useAuth()
  const admin = has(user, 'runtime_admin')
  const directory = useQuery<Identity[]>(admin ? '/governance/principals' : null)
  const accounts = directory.data || [user]
  const tabs: [Section, string][] = [
    ['policy', 'Policy simulator'],
    ['accounts', admin ? 'Identities' : 'My access'],
  ]
  if (has(user, 'operator', 'supervisor', 'runtime_admin') && !has(user, 'auditor'))
    tabs.push(['memory', 'Reviewed memory'])
  if (admin) tabs.push(['availability', 'Graph availability'])
  const view = tabs.find(([key]) => key === params.get('view'))?.[0] || 'policy'
  return (
    <>
      <PageTitle
        title="Governance"
        description="Inspect identity attributes, check access decisions and review retained context."
      />
      <div className="stack">
        <Segments<Section>
          name="Governance view"
          items={tabs}
          value={view}
          onChange={(v) => go('/app/governance?view=' + v)}
        />
        <ErrorBox error={directory.error} retry={directory.reload} />
        {view === 'policy' && <Policy accounts={accounts} />}
        {view === 'accounts' && <Identities accounts={accounts} />}
        {view === 'availability' && admin && <Availability />}
        {view === 'memory' && <Memory />}
      </div>
    </>
  )
}
