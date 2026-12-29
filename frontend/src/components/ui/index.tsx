import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type ComponentProps,
  type ReactNode,
} from 'react'
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  Circle,
  CircleDashed,
  Clock3,
  Copy,
  Info,
  LoaderCircle,
  LockKeyhole,
  X,
  XCircle,
  type LucideIcon,
} from 'lucide-react'
import { LaraApiError } from '../../api/errors'
import type { Query } from '../../api/runtime'
import { label, Link } from '../navigation'

const date = new Intl.DateTimeFormat(undefined, {
  month: 'short',
  day: 'numeric',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})
const time = new Intl.DateTimeFormat(undefined, {
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
})
export function when(iso?: string | null, short = false) {
  if (!iso || Number.isNaN(Date.parse(iso))) return '—'
  return (short ? time : date).format(new Date(iso))
}
export function pct(score: number) {
  return Number.isFinite(score) ? (score * 100).toFixed(1).replace(/\.0$/, '') + '%' : '—'
}
export function Brand() {
  return (
    <div className="brand">
      <img src="/lara.svg" width="40" height="40" alt="" />
      <span>LARA</span>
    </div>
  )
}
export function Button({
  children,
  kind = 'primary',
  busy,
  disabled,
  type = 'button',
  className = '',
  ...props
}: ComponentProps<'button'> & {
  kind?: 'primary' | 'muted' | 'danger' | 'plain' | 'ink' | 'attention'
  busy?: boolean
}) {
  return (
    <button
      type={type}
      className={['btn', kind, className].join(' ')}
      disabled={disabled || busy}
      aria-busy={busy}
      {...props}
    >
      {busy && <LoaderCircle className="spin" size={16} />}
      {children}
    </button>
  )
}
export function Jump({
  href,
  children,
  className = '',
}: {
  href: string
  children: ReactNode
  className?: string
}) {
  return (
    <Link href={href} className={'jump ' + className}>
      {children}
      <ArrowRight size={16} />
    </Link>
  )
}
export function PageTitle({
  title,
  description,
  actions,
  back,
}: {
  title: string
  description?: ReactNode
  actions?: ReactNode
  back?: ReactNode
}) {
  return (
    <header className="page-head">
      <div>
        {back}
        <h1>{title}</h1>
        {description && <div className="lead">{description}</div>}
      </div>
      {actions && <div className="actions">{actions}</div>}
    </header>
  )
}
export function Panel({
  title,
  action,
  children,
  className = '',
  ...rest
}: Omit<ComponentProps<'section'>, 'title'> & { title?: ReactNode; action?: ReactNode }) {
  return (
    <section className={'panel ' + className} {...rest}>
      {(title || action) && (
        <div className="panel-head">
          {title && <h2>{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

type Tone = 'success' | 'attention' | 'danger' | 'neutral' | 'info' | 'violet' | 'policy'
export function Badge({
  children,
  tone = 'neutral',
  icon: Icon,
}: {
  children: ReactNode
  tone?: Tone
  icon?: LucideIcon
}) {
  return (
    <span className={'badge ' + tone}>
      {Icon && <Icon size={14} />}
      {children}
    </span>
  )
}
function statusStyle(status: string): [Tone, LucideIcon] {
  if (
    [
      'PASSED',
      'PASS',
      'READY',
      'AVAILABLE',
      'ACTIVE',
      'COMPLETED',
      'APPROVED',
      'ALLOW',
      'PROMOTED',
      'CURRENT',
      'VERIFIED',
      'RESOLVED',
    ].includes(status)
  )
    return ['success', CheckCircle2]
  if (
    [
      'AWAITING_APPROVAL',
      'REQUIRE_APPROVAL',
      'PENDING',
      'NEEDS_REVIEW',
      'NEEDS_INPUT',
      'DEGRADED',
      'PARTIAL',
      'REDACT',
    ].includes(status)
  )
    return ['attention', Clock3]
  if (['RESTRICTED', 'BLOCKED_POLICY', 'DENY', 'REDACTED'].includes(status))
    return ['policy', LockKeyhole]
  if (
    ['REJECTED', 'FAILED', 'UNREACHABLE', 'MODEL_MISSING', 'FAIL', 'BLOCKED', 'REVOKED'].includes(status)
  )
    return ['danger', XCircle]
  if (
    [
      'ROUTING',
      'PLANNING',
      'RETRIEVING',
      'QUEUED',
      'VERIFYING',
      'EXECUTING',
      'DELEGATING',
      'CANDIDATE_CREATED',
    ].includes(status)
  )
    return ['info', CircleDashed]
  return ['neutral', Circle]
}
export function Status({ value }: { value: string }) {
  const [tone, Icon] = statusStyle(value.toUpperCase())
  return (
    <Badge tone={tone} icon={Icon}>
      {label(value)}
    </Badge>
  )
}
export function Notice({ tone = 'info', children }: { tone?: Tone; children: ReactNode }) {
  const Icon =
    tone === 'danger'
      ? AlertCircle
      : tone === 'attention'
        ? AlertTriangle
        : tone === 'success'
          ? CheckCircle2
          : tone === 'policy'
            ? LockKeyhole
            : Info
  return (
    <div className={'notice ' + tone} role={tone === 'danger' ? 'alert' : 'status'}>
      <Icon size={18} />
      <div>{children}</div>
    </div>
  )
}
export function ErrorBox({ error, retry }: { error?: Error | null; retry?: () => void }) {
  if (!error) return null
  return (
    <Notice tone="danger">
      {error.message}
      {error instanceof LaraApiError && error.requestId && (
        <code className="block">{error.requestId}</code>
      )}
      {retry && (
        <Button kind="plain" onClick={retry}>
          Try again
        </Button>
      )}
    </Notice>
  )
}
export function Loading({ text = 'Loading workspace…' }: { text?: string }) {
  return (
    <div className="loading" role="status">
      <LoaderCircle size={18} className="spin" />
      {text}
    </div>
  )
}
export function Empty({
  icon: Icon,
  title,
  children,
  action,
}: {
  icon: LucideIcon
  title: string
  children?: ReactNode
  action?: ReactNode
}) {
  return (
    <div className="empty">
      <Icon size={28} />
      <h3>{title}</h3>
      {children && <p>{children}</p>}
      {action}
    </div>
  )
}
export function QueryView<T>({
  query,
  children,
  loading,
}: {
  query: Query<T>
  children: (data: T) => ReactNode
  loading?: string
}) {
  if (query.error) return <ErrorBox error={query.error} retry={query.reload} />
  if (query.data === undefined) return <Loading text={loading} />
  return <>{children(query.data)}</>
}
export function Meta({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="key-values">
      {items.map(([k, v]) => (
        <div key={k}>
          <dt>{k}</dt>
          <dd>{v ?? '—'}</dd>
        </div>
      ))}
    </dl>
  )
}
export function Clipboard({ value, name = 'ID' }: { value: string; name?: string }) {
  const [state, setState] = useState('')
  const ref = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearTimeout(ref.current), [])
  async function copy() {
    try {
      await navigator.clipboard.writeText(value)
      setState('Copied')
    } catch {
      setState('Select the text to copy')
    }
    window.clearTimeout(ref.current)
    ref.current = window.setTimeout(() => setState(''), 2400)
  }
  return (
    <span className="clipboard">
      <code>{value}</code>
      <button type="button" aria-label={'Copy ' + name} onClick={copy}>
        {state === 'Copied' ? <Check size={14} /> : <Copy size={14} />}
      </button>
      {state && <small role="status">{state}</small>}
    </span>
  )
}
export function Dialog({
  title,
  onClose,
  children,
  className = '',
}: {
  title: string
  onClose: () => void
  children: ReactNode
  className?: string
}) {
  const element = useRef<HTMLDialogElement>(null)
  const id = useId()
  useLayoutEffect(() => {
    const modal = element.current!
    modal.showModal()
    const old = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    modal.querySelector<HTMLElement>('[data-initial-focus]')?.focus()
    return () => {
      modal.close()
      document.body.style.overflow = old
    }
  }, [])
  return (
    <dialog
      ref={element}
      aria-labelledby={id}
      className={'dialog ' + className}
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      onClick={(event) => {
        if (event.target === element.current) onClose()
      }}
    >
      <div className="dialog-body">
        <div className="row between">
          <h2 id={id}>{title}</h2>
          <button className="icon-btn" type="button" aria-label="Close" onClick={onClose}>
            <X size={20} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  )
}
export function Segments<T extends string>({
  name,
  items,
  value,
  onChange,
}: {
  name: string
  items: [T, ReactNode][]
  value: T
  onChange: (value: T) => void
}) {
  return (
    <div className="segments" role="group" aria-label={name}>
      {items.map(([key, text]) => (
        <button type="button" key={key} aria-pressed={key === value} onClick={() => onChange(key)}>
          {text}
        </button>
      ))}
    </div>
  )
}
export function ObjectDetails({ data, title = 'View record' }: { data: unknown; title?: string }) {
  return (
    <details className="object">
      <summary>{title}</summary>
      <pre>{JSON.stringify(data, null, 2)}</pre>
    </details>
  )
}
