import { useState } from 'react'
import {
  ArrowRight,
  Check,
  FileSearch,
  Fingerprint,
  HardHat,
  KeyRound,
  LockKeyhole,
  ScanEye,
  Settings2,
  ShieldCheck,
  type LucideIcon,
} from 'lucide-react'
import type { Identity } from '../../api/domain'
import { post, useAction, useQuery } from '../../api/runtime'
import { label } from '../../components/navigation'
import { Brand, Button, ErrorBox, Notice, QueryView } from '../../components/ui'
import './login.css'

interface Options {
  demo: boolean
  identities: Identity[]
}
interface LoginProps {
  onSuccess: (user: Identity) => void
  current?: Identity
}
const roles = ['operator', 'supervisor', 'runtime_admin', 'auditor']
const icons: Record<string, LucideIcon> = {
  operator: HardHat,
  supervisor: ShieldCheck,
  runtime_admin: Settings2,
  auditor: ScanEye,
}
export function Avatar({ user }: { user: Identity }) {
  const Icon = icons[user.roles[0]] || Fingerprint
  return (
    <span className={'avatar ' + user.roles[0]} aria-hidden="true">
      <Icon size={22} />
    </span>
  )
}
function Credentials({ options, onSuccess, current }: LoginProps & { options: Options }) {
  const choices = options.identities
    .filter((p) => p.principal_id !== current?.principal_id)
    .sort((a, b) => roles.indexOf(a.roles[0]) - roles.indexOf(b.roles[0]))
  const hasDemo = options.demo && choices.length > 0
  const [usePassword, setPassword] = useState(!hasDemo)
  const [chosen, setChosen] = useState(choices[0])
  const action = useAction()
  return (
    <form
      className="login-form"
      onSubmit={(event) => {
        event.preventDefault()
        const data = new FormData(event.currentTarget)
        const credentials = usePassword
          ? { principal_id: String(data.get('username')).trim(), password: data.get('password') }
          : { principal_id: chosen.principal_id }
        void action.run(
          () =>
            post<{ principal: Identity }>(usePassword ? '/auth/login' : '/auth/demo-login', credentials),
          (result) => onSuccess(result.principal),
        )
      }}
    >
      {!current && (
        <div className="stack-xs">
          <h2>{usePassword ? 'Sign in' : 'Choose an identity'}</h2>
          <p className="muted-text">
            {usePassword
              ? 'Use your provisioned workbench account.'
              : 'Each role has its own permissions and view of the same system.'}
          </p>
        </div>
      )}
      {usePassword ? (
        <div className="stack">
          <label className="field">
            Account ID
            <input
              name="username"
              required
              autoComplete="username"
              autoCapitalize="none"
              maxLength={80}
            />
          </label>
          <label className="field">
            Password
            <input
              name="password"
              type="password"
              required
              autoComplete="current-password"
              maxLength={512}
            />
          </label>
        </div>
      ) : (
        <fieldset className="identities" disabled={action.busy}>
          <legend className="sr">Demo identities</legend>
          {choices.map((user) => (
            <label className="identity" key={user.principal_id}>
              <input
                type="radio"
                className="sr"
                name="account"
                value={user.principal_id}
                checked={chosen.principal_id === user.principal_id}
                onChange={() => {
                  setChosen(user)
                  action.reset()
                }}
              />
              <Avatar user={user} />
              <span>
                <strong>{label(user.roles[0])}</strong>
                <small>
                  {user.display_name} · {label(user.attributes.department)}
                </small>
              </span>
              <span className="selected-check">
                <Check size={14} />
              </span>
            </label>
          ))}
        </fieldset>
      )}
      <ErrorBox error={action.error} />
      <div className="login-actions">
        <Button type="submit" className="full large" busy={action.busy}>
          {usePassword ? 'Sign in' : (current ? 'Switch to ' : 'Continue as ') + label(chosen.roles[0])}
          <ArrowRight size={19} />
        </Button>
        {hasDemo && (
          <Button
            kind="plain"
            disabled={action.busy}
            onClick={() => {
              action.reset()
              setPassword(!usePassword)
            }}
          >
            {usePassword ? (
              <>
                <Fingerprint size={16} />
                Use a demo identity
              </>
            ) : (
              <>
                <KeyRound size={16} />
                Sign in with credentials
              </>
            )}
          </Button>
        )}
      </div>
    </form>
  )
}
export function LoginForm(props: LoginProps) {
  const query = useQuery<Options>('/auth/options')
  return (
    <QueryView query={query} loading="Loading sign-in options…">
      {(options) => <Credentials options={options} {...props} />}
    </QueryView>
  )
}
export function LoginPage({ expired, onSuccess }: LoginProps & { expired: boolean }) {
  const query = useQuery<Options>('/auth/options')
  const demo = query.data?.demo
  return (
    <main className="login">
      <header className="login-head">
        <div className="login-brand">
          <Brand />
          <span>Lattice Agentic Runtime Accelerator</span>
        </div>
        {query.data && (
          <div className="environment">
            {demo ? <FileSearch size={16} /> : <LockKeyhole size={16} />}
            {demo ? 'Synthetic demo environment' : 'Account access'}
          </div>
        )}
      </header>
      <div className="login-main">
        <section className="login-intro">
          <img className="login-art" src="/lattice.svg" width="720" height="332" alt="" />
          <h1>
            Enterprise <br />
            workbench<span>.</span>
          </h1>
          <p>
            Trace an incident from the first report to a verified, supervisor-reviewed maintenance
            request.
          </p>
        </section>
        <section className="login-panel">
          {expired && <Notice tone="attention">Your session has ended. Sign in to continue.</Notice>}
          <QueryView query={query} loading="Loading sign-in options…">
            {(options) => <Credentials options={options} onSuccess={onSuccess} />}
          </QueryView>
        </section>
      </div>
      <footer className="login-footer">
        <LockKeyhole size={14} />
        {demo
          ? 'Synthetic records only. Maintenance actions are simulated.'
          : 'Access is scoped to your organisation and role.'}
      </footer>
    </main>
  )
}
