import { useEffect, useState } from 'react'
import { usePublicSession } from './usePublicSession'
import { useAppDataSource } from '../data/app-data-source'

export const INBOX_OPENED_EVENT = 'open-practices:inbox-opened'

export function useInboxStatus() {
  const { session } = usePublicSession()
  const dataSource = useAppDataSource()
  const accountKey = session?.signedIn
    ? JSON.stringify([session.profileId, session.ownedProfileIds ?? []])
    : ''
  const [status, setStatus] = useState<{ accountKey: string; hasUnread: boolean }>({ accountKey: '', hasUnread: false })

  useEffect(() => {
    if (!accountKey) {
      setStatus({ accountKey, hasUnread: false })
      return
    }

    let active = true
    let requestId = 0
    let controller: AbortController | null = null
    let refreshTimer: number | undefined
    const refresh = async () => {
      controller?.abort()
      const currentId = ++requestId
      const current = new AbortController()
      controller = current
      try {
        const response = await dataSource.request('/api/profile/inbox-status', {
          cache: 'no-store', headers: { Accept: 'application/json' }, signal: current.signal,
        })
        if (!response.ok) return
        const payload = await response.json() as { hasUnread?: unknown }
        if (active && !current.signal.aborted && currentId === requestId) {
          setStatus({ accountKey, hasUnread: payload.hasUnread === true })
        }
      } catch {
        // Keep the last known indicator when a refresh fails.
      }
    }
    const onFocus = () => { void refresh() }
    const onVisibility = () => { if (document.visibilityState === 'visible') void refresh() }
    const onInboxOpened = () => {
      ++requestId
      controller?.abort()
      setStatus({ accountKey, hasUnread: false })
    }
    const onTimer = () => { if (document.visibilityState === 'visible') void refresh() }

    void refresh()
    window.addEventListener('focus', onFocus)
    document.addEventListener('visibilitychange', onVisibility)
    window.addEventListener(INBOX_OPENED_EVENT, onInboxOpened)
    refreshTimer = window.setInterval(onTimer, 60_000)
    return () => {
      active = false
      ++requestId
      controller?.abort()
      window.clearInterval(refreshTimer)
      window.removeEventListener('focus', onFocus)
      document.removeEventListener('visibilitychange', onVisibility)
      window.removeEventListener(INBOX_OPENED_EVENT, onInboxOpened)
    }
  }, [accountKey, dataSource])

  return Boolean(accountKey && status.accountKey === accountKey && status.hasUnread)
}
