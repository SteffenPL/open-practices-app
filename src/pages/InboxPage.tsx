import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'
import { useAppDataSource } from '../data/app-data-source'
import { INBOX_OPENED_EVENT } from '../auth/useInboxStatus'
import { Button } from '../components/ui/button'
import './inbox.css'

interface InboxItem {
  id: string
  kind: 'like' | 'use' | 'comment' | 'reply'
  actorName: string
  targetLabel: string
  excerpt: string
  url: string
  createdAt: string
}

interface InboxResponse {
  items: InboxItem[]
  nextCursor: string | null
}

const verbs = { like: 'liked', use: 'used', comment: 'commented on', reply: 'replied to' }
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

function ActivityList() {
  const dataSource = useAppDataSource()
  const [items, setItems] = useState<InboxItem[]>([])
  const [cursor, setCursor] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const request = useRef<AbortController | null>(null)

  const load = useCallback(async (after: string | null, acknowledge = false) => {
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setLoading(true)
    setError('')
    try {
      const query = after ? `?cursor=${encodeURIComponent(after)}` : ''
      const response = await dataSource.request(acknowledge ? '/api/inbox/open' : `/api/inbox${query}`, {
        method: acknowledge ? 'POST' : 'GET',
        cache: 'no-store', headers: { Accept: 'application/json' }, signal: controller.signal,
      })
      if (!response.ok) throw new Error('Could not load your inbox.')
      const payload: InboxResponse = await response.json()
      if (controller.signal.aborted) return
      if (acknowledge) window.dispatchEvent(new Event(INBOX_OPENED_EVENT))
      setItems(current => {
        if (!after) return payload.items
        const seen = new Set(current.map(item => item.id))
        return [...current, ...payload.items.filter(item => !seen.has(item.id))]
      })
      setCursor(payload.nextCursor)
    } catch {
      if (!controller.signal.aborted) setError('Could not load your inbox.')
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }, [dataSource])

  useEffect(() => {
    let active = true
    queueMicrotask(() => { if (active) void load(null, true) })
    return () => { active = false; request.current?.abort() }
  }, [load])

  return <>
    {items.length > 0 && <ol className="inbox-list" aria-label="Recent activity">
      {items.map(item => <li className="inbox-item" key={item.id}>
        <Link className="inbox-item-link" to={item.url}>
          <span className="inbox-item-copy"><strong>{item.actorName}</strong> {verbs[item.kind]} <span className="inbox-target">{item.targetLabel}</span></span>
          {item.excerpt && <span className="inbox-excerpt">{item.excerpt}</span>}
        </Link>
        <time className="inbox-time" dateTime={item.createdAt}>{dateFormat.format(new Date(item.createdAt))}</time>
      </li>)}
    </ol>}
    {loading && !items.length && <p role="status">Loading inbox…</p>}
    {!loading && !error && !items.length && <p className="inbox-empty">No activity yet.</p>}
    {error ? <div className="inbox-error" role="alert"><p>{error}</p><Button type="button" variant="outline" onClick={() => void load(cursor, !cursor)}>Retry</Button></div>
      : cursor && <div className="inbox-more"><Button type="button" variant="outline" disabled={loading} onClick={() => void load(cursor)}>{loading ? 'Loading…' : 'Load more'}</Button></div>}
  </>
}

export function InboxPage() {
  const location = useLocation()
  const { session, loading } = usePublicSession()
  return <main className="timeline-page"><div className="timeline-shell inbox-page">
    <header className="inbox-heading"><h1>Inbox</h1></header>
    {loading ? <p role="status">Loading inbox…</p> : session?.signedIn
      ? <ActivityList key={JSON.stringify([location.key, session.profileId, session.ownedProfileIds])} />
      : <><p className="inbox-empty">Sign in to see activity on your Practices, Skills, and Bundles.</p>
        <Button asChild><a href="/auth/google/start?inbox=1">Sign in</a></Button></>}
  </div></main>
}
