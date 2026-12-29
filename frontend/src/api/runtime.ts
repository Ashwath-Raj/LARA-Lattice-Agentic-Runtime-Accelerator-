import { useCallback, useEffect, useRef, useState } from 'react'
import { httpFetch } from './transport'
import { LaraApiError } from './errors'

export function reason(error: unknown) {
  return error instanceof Error ? error.message : 'The runtime could not complete this request.'
}
export const sessionExpired = 'lara:session-expired'

let activePrincipal: string | undefined
export function bindIdentity(principal?: string) {
  activePrincipal = principal
}

async function send<T>(path: string, init: RequestInit): Promise<T> {
  try {
    const headers = new Headers(init.headers)
    if (activePrincipal) headers.set('X-Lara-Principal', activePrincipal)
    return await httpFetch<T>(path, { ...init, headers, cache: 'no-store' })
  } catch (error) {
    if (error instanceof LaraApiError && error.statusCode === 401 && !path.startsWith('/auth/')) {
      window.dispatchEvent(new Event(sessionExpired))
    }
    throw error
  }
}
export function get<T>(path: string, signal?: AbortSignal) {
  return send<T>(path, { signal })
}
export function post<T>(path: string, body: unknown = {}, key?: string, signal?: AbortSignal) {
  return send<T>(path, {
    method: 'POST',
    signal,
    headers: key ? { 'Idempotency-Key': key } : undefined,
    body: body instanceof FormData ? body : JSON.stringify(body),
  })
}
export function requestKey() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) =>
    byte.toString(16).padStart(2, '0'),
  ).join('')
}

interface Snapshot<T> {
  key: string
  data?: T
  error?: Error
}
export interface Query<T> {
  data?: T
  error?: Error
  loading: boolean
  reload: () => void
}

// Cancel superseded requests. A response is only visible for the exact URL and body
// that produced it, including while switching cases or changing route purpose.
export function useQuery<T>(
  path: string | null,
  options: {
    poll?: number | ((data: T) => number)
    preview?: unknown
  } = {},
): Query<T> {
  const preview = JSON.stringify(options.preview)
  const key = JSON.stringify([path, preview])
  const [snapshot, setSnapshot] = useState<Snapshot<T>>()
  const [revision, setRevision] = useState(0)
  const reload = useCallback(() => setRevision((v) => v + 1), [])
  const poll = useRef(options.poll)
  useEffect(() => {
    poll.current = options.poll
  })
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    const { signal } = controller
    let timer: number | undefined
    async function read() {
      if (!path || signal.aborted) return
      try {
        const data =
          preview === undefined
            ? await get<T>(path, signal)
            : await post<T>(path, JSON.parse(preview), undefined, signal)
        if (signal.aborted) return
        setSnapshot({ key, data })
        const delay = typeof poll.current === 'function' ? poll.current(data) : poll.current
        if (delay && delay > 0) timer = window.setTimeout(read, delay)
      } catch (error) {
        if (!signal.aborted)
          setSnapshot({ key, error: error instanceof Error ? error : new Error(reason(error)) })
      }
    }
    void read()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [key, path, preview, revision])
  const current = snapshot?.key === key ? snapshot : undefined
  return { data: current?.data, error: current?.error, loading: !!path && !current, reload }
}

// Lock synchronously so a double click can't send two mutations before React renders.
export function useAction() {
  const [error, setError] = useState<Error>()
  const [busy, setBusy] = useState(false)
  const lock = useRef(false)
  const mounted = useRef(true)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])
  async function run<T>(work: () => Promise<T>, onSuccess?: (value: T) => void) {
    if (lock.current) return
    lock.current = true
    setBusy(true)
    setError(undefined)
    try {
      const value = await work()
      if (mounted.current) onSuccess?.(value)
    } catch (error) {
      if (mounted.current) setError(error instanceof Error ? error : new Error(reason(error)))
    } finally {
      lock.current = false
      if (mounted.current) setBusy(false)
    }
  }
  return { run, busy, error, reset: () => setError(undefined) }
}
