import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { formatDate } from '../lib/markdown'
import { isSignificantPublicUpdate, type PublicPractice } from '../lib/publicApi'
import { usePublicSession } from '../auth/usePublicSession'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import './timeline.css'

type Props = {
  practices: PublicPractice[]
  tools: Record<string, unknown[]>
  mentions: Record<string, unknown[]>
  onSearchChange: (value: string) => void
  searchQuery: string
  loading: boolean
  loadingMore: boolean
  error: string | null
  onLoadMore: () => void
  hasMore: boolean
}
type Reply = { id: string; body: string; display_name: string | null; created_at: string }

async function write(path: string, body: object = {}) {
  const response = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Open-Practices': '1' }, body: JSON.stringify(body) })
  const result = await response.json().catch(() => ({})) as { error?: string; active?: boolean }
  if (!response.ok) throw new Error(result.error || 'Could not save this change.')
  return result
}

function Thread({ practice, onCount }: { practice: PublicPractice; onCount: (count: number) => void }) {
  const { session } = usePublicSession()
  const [replies, setReplies] = useState<Reply[]>([])
  const [body, setBody] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    let live = true
    fetch(`/api/practices/${practice.id}/comments`).then(r => r.json()).then(data => { if (live) { const items = (data.items ?? []) as Reply[]; setReplies(items); onCount(items.length) } }).catch(() => setError('Replies could not be loaded.'))
    return () => { live = false }
  }, [practice.id, onCount])
  async function reply(event: React.FormEvent) {
    event.preventDefault(); if (!body.trim() || busy) return
    setBusy(true); setError('')
    try {
      await write(`/api/practices/${practice.id}/comments`, { body })
      const response = await fetch(`/api/practices/${practice.id}/comments`)
      const data = await response.json() as { items: Reply[] }
      setReplies(data.items); onCount(data.items.length); setBody('')
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not reply.') }
    finally { setBusy(false) }
  }
  return <section className="practice-thread" aria-label="Replies">
    <header><strong>Replies</strong><button aria-label="Close replies" onClick={() => window.dispatchEvent(new CustomEvent('close-practice-thread'))}>×</button></header>
    <div className="thread-messages">{replies.map(item => <article key={item.id}><b>{item.display_name || 'Open Practices'}</b><p>{item.body}</p><time>{formatDate(item.created_at)}</time></article>)}{!replies.length && <p className="muted">No replies yet.</p>}</div>
    {session?.signedIn ? <form onSubmit={event => void reply(event)}><textarea aria-label="Write a reply" placeholder="Write a reply…" value={body} onChange={event => setBody(event.target.value)} rows={3} /><button className="primary" disabled={busy || !body.trim()}>{busy ? 'Replying…' : 'Reply'}</button></form> : <a href="/auth/google/start">Sign in to reply</a>}
    {error && <p role="alert">{error}</p>}
  </section>
}

function PracticePost({ practice }: { practice: PublicPractice }) {
  const { session } = usePublicSession()
  const [count, setCount] = useState(practice.reply_count ?? 0)
  const [thread, setThread] = useState(false)
  const [hearted, setHearted] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { const close = () => setThread(false); window.addEventListener('close-practice-thread', close); return () => window.removeEventListener('close-practice-thread', close) }, [])
  async function action(kind: 'heart' | 'save') {
    if (!session?.signedIn) { window.location.href = '/auth/google/start'; return }
    try { const result = await write(`/api/practices/${practice.id}/${kind}`); kind === 'heart' ? setHearted(Boolean(result.active)) : setSaved(Boolean(result.active)) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not save this change.') }
  }
  const date = isSignificantPublicUpdate(practice) ? practice.last_significant_at : practice.published_at
  const authorName = practice.author?.display_name || 'Open Practices'
  return <article className={`timeline-post${thread ? ' has-thread' : ''}`}>
    <div className="timeline-post-avatar">{practice.author?.avatar_url ? <img src={practice.author.avatar_url} alt="" /> : authorName.slice(0, 1)}</div>
    <div className="timeline-post-content">
      <div className="timeline-byline"><Link to={`/practice/${practice.id}`}><b>{authorName}</b><time dateTime={date}>{formatDate(date)}</time></Link></div>
      <div className="timeline-post-body"><Markdown remarkPlugins={[remarkGfm]} components={{ a: ({ href, children }) => /^https?:\/\//i.test(href ?? '') ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a> : <a href={href}>{children}</a> }}>{practice.body}</Markdown></div>
      <div className="timeline-post-actions">
        <button className={`heart-action${hearted ? ' is-active' : ''}`} aria-pressed={hearted} onClick={() => void action('heart')}><svg className="heart-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7.2-4.35-9.7-8.4C-.6 6.8 5.8 2.2 12 8.1c6.2-5.9 12.6-1.3 9.7 4.5C19.2 16.65 12 21 12 21Z" /></svg><span>Appreciate</span></button>
        <button className={`save-action${saved ? ' is-active' : ''}`} aria-pressed={saved} onClick={() => void action('save')}><span aria-hidden="true">＋</span><span>{saved ? 'Added' : 'Add to my practices'}</span></button>
        <button className="reply-action" aria-expanded={thread} onClick={() => { const opening = !thread; window.dispatchEvent(new CustomEvent('close-practice-thread')); if (opening) setThread(true) }}>{count} {count === 1 ? 'reply' : 'replies'}</button>
      </div>
      {error && <p role="alert" className="timeline-error">{error}</p>}
      {thread && <Thread practice={practice} onCount={setCount} />}
    </div>
  </article>
}

export function TimelineFeed({ practices, searchQuery, onSearchChange, loading, loadingMore, error, onLoadMore, hasMore }: Props) {
  const query = searchQuery.trim().toLowerCase()
  const visible = practices.filter(item => !query || `${item.body} ${item.author?.display_name ?? ''}`.toLowerCase().includes(query))
  return <main className="timeline-page"><div className="timeline-shell">
    <header className="feed-heading"><h1>Feed</h1><div className="feed-controls"><input type="search" aria-label="Search practices" placeholder="Search practices" value={searchQuery} onChange={event => onSearchChange(event.target.value)} /><Link className="primary-as-link" to="/new">＋ Share</Link></div></header>
    <section className="timeline-feed" aria-label="Practices">
      {loading && practices.length === 0 && <p className="timeline-state">Loading practices…</p>}
      {error && <p className="timeline-error" role="alert">{error}</p>}
      {!loading && !error && practices.length === 0 && <p className="timeline-empty">No practices shared yet. <Link to="/new">Share the first one.</Link></p>}
      {visible.map(practice => <PracticePost key={practice.id} practice={practice} />)}
      {!loading && practices.length > 0 && visible.length === 0 && <p className="timeline-state">No matching practices.</p>}
      {hasMore && <button className="timeline-load-more" onClick={onLoadMore} disabled={loadingMore}>{loadingMore ? 'Loading…' : 'Load more'}</button>}
    </section>
  </div></main>
}
