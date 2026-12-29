import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import type { Identity } from '../../api/domain'
import { LaraApiError } from '../../api/errors'
import { bindIdentity, get, post, sessionExpired } from '../../api/runtime'
import { Brand, ErrorBox, Loading } from '../../components/ui'
import { go } from '../../components/navigation'
import { LoginPage } from './LoginPage'

interface Auth {
  user: Identity
  signOut: () => Promise<void>
  signIn: (identity: Identity) => void
}
const Context = createContext<Auth | null>(null)
export function useAuth() {
  const ctx = useContext(Context)
  if (!ctx) throw new Error('A signed-in identity is required')
  return ctx
}
const changeKey = 'lara:session-changed'
function notifyTabs() {
  try {
    localStorage.setItem(changeKey, Date.now().toString())
  } catch {
    /* Optional when storage is blocked. */
  }
}
export function AuthBoundary({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Identity | null>()
  const [failure, setFailure] = useState<Error>()
  const [revision, setRevision] = useState(0)
  const [expired, setExpired] = useState(false)
  function setIdentity(next: Identity | null | undefined) {
    bindIdentity(next?.principal_id)
    setFailure(undefined)
    setUser((old) => (JSON.stringify(old) === JSON.stringify(next) ? old : next))
  }
  function refresh() {
    setIdentity(undefined)
    setRevision((v) => v + 1)
  }
  useEffect(() => {
    const controller = new AbortController()
    let reading = false
    async function restore() {
      if (reading || (document.visibilityState === 'hidden' && user !== undefined)) return
      reading = true
      try {
        const identity = await get<Identity>('/auth/me', controller.signal)
        if (!controller.signal.aborted) setIdentity(identity)
      } catch (error) {
        if (controller.signal.aborted) return
        if (error instanceof LaraApiError && error.statusCode === 401) {
          if (user) setExpired(true)
          setIdentity(null)
        } else setFailure(error as Error)
      } finally {
        reading = false
      }
    }
    function lost() {
      setExpired(true)
      setIdentity(null)
    }
    function sync(event: StorageEvent) {
      if (event.key === changeKey) refresh()
    }
    if (user === undefined) void restore()
    const timer = user ? window.setInterval(restore, 60000) : undefined
    if (user) window.addEventListener('focus', restore)
    window.addEventListener('storage', sync)
    window.addEventListener(sessionExpired, lost)
    return () => {
      controller.abort()
      window.clearInterval(timer)
      window.removeEventListener('focus', restore)
      window.removeEventListener('storage', sync)
      window.removeEventListener(sessionExpired, lost)
    }
  }, [user, revision])
  function signIn(identity: Identity) {
    setExpired(false)
    setIdentity(identity)
    notifyTabs()
    if (!location.pathname.startsWith('/app/')) go('/app/workbench', true)
  }
  async function signOut() {
    try {
      await post('/auth/logout')
    } catch (error) {
      if (!(error instanceof LaraApiError && error.statusCode === 401)) throw error
    }
    setIdentity(null)
    go('/login', true)
    notifyTabs()
  }
  if (failure || user === undefined)
    return (
      <div className="session-screen">
        <Brand />
        {failure ? <ErrorBox error={failure} retry={refresh} /> : <Loading text="Restoring session…" />}
      </div>
    )
  if (!user) return <LoginPage expired={expired} onSuccess={signIn} />
  return (
    <Context.Provider key={JSON.stringify(user)} value={{ user, signIn, signOut }}>
      {children}
    </Context.Provider>
  )
}
