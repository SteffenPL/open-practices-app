import './timeline.css'
import { useEffect, useRef, useState } from 'react'
import { PracticeCard, PracticeEditor, type ArtifactSubject, type PracticeItem, type ReplyItem } from './PracticeEditor'
import { PracticeDiscussion } from './PracticePage'
import { useSearchParams } from 'react-router-dom'

type FeedDiscussion = { id: string; item: PracticeItem | null; replies: ReplyItem[]; loading: boolean; error?: string }

export function TimelineFeed() {
  const [searchParams] = useSearchParams()
  const sourceUrl = searchParams.get('source') || undefined
  const aboutId = searchParams.get('about') || undefined
  const [subjectArtifact, setSubjectArtifact] = useState<ArtifactSubject | null>(null)
  const [subjectError, setSubjectError] = useState('')
  const [items, setItems] = useState<PracticeItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [hasMore, setHasMore] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [discussion, setDiscussion] = useState<FeedDiscussion | null>(null)
  const discussionRequest = useRef<AbortController | null>(null)
  async function openDiscussion(id: string) {
    if (discussion?.id === id) {
      discussionRequest.current?.abort()
      setDiscussion(null)
      return
    }
    discussionRequest.current?.abort()
    const controller = new AbortController()
    discussionRequest.current = controller
    setDiscussion({ id, item: null, replies: [], loading: true })
    try {
      const response = await fetch(`/api/practices/${encodeURIComponent(id)}`, { headers: { Accept: 'application/json' }, signal: controller.signal })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.error || 'Could not load replies.')
      if (!controller.signal.aborted) setDiscussion({ id, item: payload.item as PracticeItem, replies: (payload.replies ?? []) as ReplyItem[], loading: false })
    } catch (cause) {
      if (!controller.signal.aborted) setDiscussion({ id, item: null, replies: [], loading: false, error: cause instanceof Error ? cause.message : 'Could not load replies.' })
    }
  }
  async function load(last?: PracticeItem) {
    if (last) setLoadingMore(true)
    const suffix = last ? '?' + new URLSearchParams({ before: last.published_at, before_id: last.id }) : ''
    try {
      const response = await fetch('/api/practices' + suffix, { headers: { Accept: 'application/json' } })
      if (!response.ok) throw new Error('Could not load Practices.')
      const payload = await response.json()
      const page: PracticeItem[] = Array.isArray(payload.items) ? payload.items : []
      setItems(current => last ? [...current, ...page] : page)
      setHasMore(payload.has_more === true)
      setError('')
    } catch {
      setError('Practices could not be loaded. Try again in a moment.')
    } finally { setLoading(false); setLoadingMore(false) }
  }
  useEffect(() => { void load() }, [])
  useEffect(() => {
    let active = true
    setSubjectArtifact(null)
    setSubjectError('')
    if (!aboutId) return () => { active = false }
    void fetch(`/api/artifacts/${encodeURIComponent(aboutId)}`, { headers: { Accept: 'application/json' } })
      .then(async response => {
        const payload = await response.json()
        if (!response.ok || !payload.item) throw new Error(payload.error || 'Could not load this artifact.')
        if (payload.item.removed) throw new Error('This artifact has been removed.')
        if (active) setSubjectArtifact({ id: payload.item.id, title: payload.item.title, permalink: payload.item.permalink, removed: false })
      })
      .catch(cause => { if (active) setSubjectError(cause instanceof Error ? cause.message : 'Could not load this artifact.') })
    return () => { active = false }
  }, [aboutId])
  function addPublished(item: PracticeItem) {
    setItems(current => [item, ...current])
  }
  useEffect(() => () => discussionRequest.current?.abort(), [])
  return <main className="timeline-page">
    <div className={`timeline-shell${discussion ? ' has-discussion' : ''}`}>
      <div className="timeline-main">
      <header className="feed-heading"><h1>Feed</h1></header>
      {aboutId && !subjectArtifact ? <p role={subjectError ? 'alert' : 'status'}>{subjectError || 'Loading artifact…'}</p> : <PracticeEditor key={subjectArtifact?.id || sourceUrl || 'blank'} onPublished={addPublished} subjectArtifact={subjectArtifact} sourceUrl={sourceUrl} />}
      <section className="timeline-feed" aria-label="Practices">
        {loading && <p className="timeline-empty" role="status">Loading practices…</p>}
        {error && <p className="timeline-error" role="alert">{error}</p>}
        {!loading && !error && items.length === 0 && <p className="timeline-empty">No practices shared yet.</p>}
        {items.map(item => <PracticeCard key={item.id} item={item} onDeleted={id => setItems(current => current.filter(entry => entry.id !== id))} onOpenReplies={id => void openDiscussion(id)} repliesOpen={discussion?.id === item.id} />)}
        {hasMore && <button type="button" disabled={loadingMore} onClick={() => void load(items[items.length - 1])}>{loadingMore ? 'Loading…' : 'Load more practices'}</button>}
      </section>
      </div>
      {discussion && <div className="feed-discussion-slot">
        {discussion.loading && <aside className="discussion-panel" aria-label="Discussion"><p role="status">Loading replies…</p></aside>}
        {discussion.error && <aside className="discussion-panel" aria-label="Discussion"><p role="alert">{discussion.error}</p></aside>}
        {discussion.item && <PracticeDiscussion id={discussion.id} replies={discussion.replies} deleted={discussion.item.deleted} onRepliesChange={update => {
          const replies = update(discussion.replies)
          setDiscussion(current => current?.id === discussion.id ? { ...current, replies } : current)
          setItems(current => current.map(item => item.id === discussion.id ? { ...item, reply_count: replies.length } : item))
        }} />}
      </div>}
    </div>
  </main>
}
