import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { PublicSessionContext, type PublicSession } from './public-session-context'

export function PublicSessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<PublicSession | null>(null)
  const [loading, setLoading] = useState(true)
  const refresh = useCallback(async () => {
    try {
      const response = await fetch('/auth/session', { cache: 'no-store', headers: { Accept: 'application/json' } })
      if (response.ok) setSession(await response.json() as PublicSession)
      else setSession(null)
    } catch {
      setSession(null)
    } finally {
      setLoading(false)
    }
  }, [])
  useEffect(() => {
    void refresh()
    window.addEventListener('focus', refresh)
    return () => window.removeEventListener('focus', refresh)
  }, [refresh])
  const setDisplayName = useCallback((displayName: string) => {
    setSession(current => current ? { ...current, displayName } : current)
  }, [])
  const value = useMemo(() => ({ session, loading, setDisplayName, refresh }), [session, loading, setDisplayName, refresh])
  return <PublicSessionContext.Provider value={value}>{children}</PublicSessionContext.Provider>
}
