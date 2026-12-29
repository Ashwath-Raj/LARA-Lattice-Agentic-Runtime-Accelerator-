import { useEffect, useState, type AnchorHTMLAttributes } from 'react'
import type { Identity, Task } from '../api/domain'

export const roleLabels: Record<string, string> = {
  operator: 'Operator',
  supervisor: 'Supervisor',
  runtime_admin: 'Runtime admin',
  auditor: 'Auditor',
}
const productNames: Record<string, string> = {
  openai: 'OpenAI compatible',
  gemini: 'Gemini',
  anthropic: 'Anthropic',
  vertex: 'Vertex AI',
  ollama: 'Ollama',
  rules: 'Evidence rules',
  sqlite: 'SQLite',
  postgres: 'PostgreSQL',
  s3: 'S3',
  gcs: 'Cloud Storage',
}
export function label(value?: string | null) {
  if (!value) return '—'
  if (Object.hasOwn(roleLabels, value)) return roleLabels[value]
  if (Object.hasOwn(productNames, value)) return productNames[value]
  const words = value
    .replace(/^[a-z]+:/i, '')
    .replace(/[_-]+/g, ' ')
    .toLowerCase()
  return (words.charAt(0).toUpperCase() + words.slice(1))
    .replace(/\bsop\b/gi, 'SOP')
    .replace(/\brms\b/gi, 'RMS')
}
export function has(user: Identity, ...roles: string[]) {
  return user.roles.some((role) => roles.includes(role))
}
export const canInvestigate = (user: Identity) =>
  has(user, 'operator', 'supervisor', 'runtime_admin') && !has(user, 'auditor')
export const isRunning = (t: Task) =>
  ['QUEUED', 'PLANNING', 'ROUTING', 'RETRIEVING', 'DELEGATING', 'VERIFYING', 'EXECUTING'].includes(
    t.status,
  )
export const taskLink = (id: string) => '/app/tasks/' + encodeURIComponent(id)
export const auditLink = (id: string) => '/app/audit?trace=' + encodeURIComponent(id)
export const routeLink = (id: string) => '/app/highways?task=' + encodeURIComponent(id)
export const approvalLink = (id: string) => '/app/approvals?id=' + encodeURIComponent(id)

export function go(to: string, replace = false) {
  if (replace) history.replaceState(null, '', to)
  else history.pushState(null, '', to)
  window.dispatchEvent(new Event('lara:navigate'))
}
export function useLocation() {
  const [href, setHref] = useState(location.href)
  useEffect(() => {
    const update = () => setHref(location.href)
    window.addEventListener('popstate', update)
    window.addEventListener('lara:navigate', update)
    return () => {
      window.removeEventListener('popstate', update)
      window.removeEventListener('lara:navigate', update)
    }
  }, [])
  const url = new URL(href)
  const [, path, section, id] = url.pathname.split('/')
  return {
    section: path === 'app' && section ? section : 'workbench',
    id,
    params: url.searchParams,
    href,
  }
}
export function Link({
  href,
  onClick,
  ...props
}: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) {
  return (
    <a
      {...props}
      href={href}
      onClick={(event) => {
        onClick?.(event)
        if (
          event.defaultPrevented ||
          event.button ||
          event.metaKey ||
          event.ctrlKey ||
          event.altKey ||
          event.shiftKey ||
          props.target
        )
          return
        event.preventDefault()
        go(href)
      }}
    />
  )
}
