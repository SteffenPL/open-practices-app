import './timeline.css'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useAppDataSource, useFeedPreviewScenario } from '../data/app-data-source'
import { PracticeCard, PracticeEditor, type ArtifactSubject, type PracticeItem, type ReplyItem } from './PracticeEditor'
import { PracticeDiscussion } from './PracticePage'
import type { FeedPreviewScenario } from './feed-preview-fixtures'

type FeedDiscussion = { id: string; item: PracticeItem | null; replies: ReplyItem[]; loading: boolean; error?: string }

export function TimelineFeed() {
  const dataSource = useAppDataSource()
  const scenario = useFeedPreviewScenario(dataSource)
  const [searchParams] = useSearchParams()
  const sourceUrl = searchParams.get('source') || undefined
  const aboutId = searchParams.get('about') || undefined
  const [subjectArtifact, setSubjectArtifact] = useState<ArtifactSubject | null>(null)
  const [subjectError, setSubjectError] = useState('')
  const [items, setItems] = useState<PracticeItem[]>([])
  const itemsRef = useRef<PracticeItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [hasMore, setHasMore] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [discussion, setDiscussion] = useState<FeedDiscussion | null>(null)
  const discussionRef = useRef<FeedDiscussion | null>(null)
  const discussionRequest = useRef<AbortController | null>(null)
  function updateDiscussion(value: FeedDiscussion | null) {
    discussionRef.current = value
    setDiscussion(value)
  }
  async function openDiscussion(id: string) {
    if (discussionRef.current?.id === id) {
      discussionRequest.current?.abort()
      updateDiscussion(null)
      return
    }
    discussionRequest.current?.abort()
    const controller = new AbortController()
    discussionRequest.current = controller
    updateDiscussion({ id, item: null, replies: [], loading: true })
    try {
      const response = await dataSource.request(`/api/practices/${encodeURIComponent(id)}`, { headers: { Accept: 'application/json' }, signal: controller.signal })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.error || 'Could not load replies.')
      if (!controller.signal.aborted && discussionRef.current?.id === id) updateDiscussion({ id, item: payload.item as PracticeItem, replies: (payload.replies ?? []) as ReplyItem[], loading: false })
    } catch (cause) {
      if (!controller.signal.aborted && discussionRef.current?.id === id) updateDiscussion({ id, item: null, replies: [], loading: false, error: cause instanceof Error ? cause.message : 'Could not load replies.' })
    }
  }
  const load = useCallback(async (last?: PracticeItem) => {
    if (last) setLoadingMore(true)
    const suffix = last ? '?' + new URLSearchParams({ before: last.published_at, before_id: last.id }) : ''
    try {
      const response = await dataSource.request('/api/practices' + suffix, { headers: { Accept: 'application/json' } })
      if (!response.ok) throw new Error('Could not load Practices.')
      const payload = await response.json()
      const page: PracticeItem[] = Array.isArray(payload.items) ? payload.items : []
      const nextItems = last ? [...itemsRef.current, ...page] : page
      itemsRef.current = nextItems
      setItems(nextItems)
      setHasMore(payload.has_more === true)
      setError('')
    } catch {
      setError('Practices could not be loaded. Try again in a moment.')
    } finally { setLoading(false); setLoadingMore(false) }
  }, [dataSource])
  useEffect(() => { setLoading(true); void load(); updateDiscussion(null) }, [dataSource, scenario, load])
  useEffect(() => {
    let active = true
    setSubjectArtifact(null)
    setSubjectError('')
    if (!aboutId) return () => { active = false }
    void dataSource.request(`/api/artifacts/${encodeURIComponent(aboutId)}`, { headers: { Accept: 'application/json' } })
      .then(async response => {
        const payload = await response.json()
        if (!response.ok || !payload.item) throw new Error(payload.error || 'Could not load this artifact.')
        if (payload.item.removed) throw new Error('This artifact has been removed.')
        if (active) setSubjectArtifact({ id: payload.item.id, title: payload.item.title, permalink: payload.item.permalink, removed: false })
      })
      .catch(cause => { if (active) setSubjectError(cause instanceof Error ? cause.message : 'Could not load this artifact.') })
    return () => { active = false }
  }, [aboutId, dataSource])
  function addPublished(item: PracticeItem | ReplyItem) {
    if ('practice_id' in item) return
    const nextItems = [item, ...itemsRef.current]
    itemsRef.current = nextItems
    setItems(nextItems)
  }
  useEffect(() => () => discussionRequest.current?.abort(), [])
  return <main className="timeline-page home-page">
    <section className="home-intro page-wrap">
      <div><p className="eyebrow">A shared notebook for working with AI</p><h1>What’s working for you?</h1><p>Small discoveries, thoughtful skills, and useful setups. Shared by people who tried them.</p></div>
      <a className="intro-aside" href="/about"><span className="intro-aside-mark" aria-hidden="true">↗</span><span>Good work travels<br />when we share it.</span></a>
    </section>
    <div className={`timeline-shell${discussion ? ' has-discussion' : ''}`}>
      <div className="timeline-main">
      <header className="feed-heading"><div><p className="eyebrow">From the community</p><h2>Recent practices</h2></div>{dataSource.mode === 'preview' && <label className="preview-scenario-picker">Example state<select aria-label="Feed example state" value={scenario} onChange={event => dataSource.setScenario(event.target.value as FeedPreviewScenario)}><option value="typical">Typical feed</option><option value="long">Long content</option><option value="empty">Empty feed</option><option value="linked-parent">Practice responding to a Skill</option></select></label>}</header>
      {aboutId && !subjectArtifact ? <p role={subjectError ? 'alert' : 'status'}>{subjectError || 'Loading artifact…'}</p> : <PracticeEditor key={subjectArtifact?.id || sourceUrl || 'blank'} onPublished={addPublished} subjectArtifact={subjectArtifact} sourceUrl={sourceUrl} />}
      <section className="timeline-feed" aria-label="Practices">
        {loading && <p className="timeline-empty" role="status">Loading practices…</p>}
        {error && <p className="timeline-error" role="alert">{error}</p>}
        {!loading && !error && items.length === 0 && <p className="timeline-empty">No practices shared yet.</p>}
        {items.map(item => <PracticeCard key={item.id} item={item} onDeleted={id => {
          const nextItems = itemsRef.current.filter(entry => entry.id !== id)
          itemsRef.current = nextItems
          setItems(nextItems)
        }} onOpenReplies={id => void openDiscussion(id)} repliesOpen={discussion?.id === item.id} />)}
        {hasMore && <button type="button" disabled={loadingMore} onClick={() => void load(items[items.length - 1])}>{loadingMore ? 'Loading…' : 'Load more practices'}</button>}
      </section>
      </div>
      {discussion && <div className="feed-discussion-slot">
        {discussion.loading && <aside className="discussion-panel" aria-label="Discussion"><p role="status">Loading replies…</p></aside>}
        {discussion.error && <aside className="discussion-panel" aria-label="Discussion"><p role="alert">{discussion.error}</p></aside>}
        {discussion.item && <PracticeDiscussion focusOnMount id={discussion.id} replies={discussion.replies} deleted={discussion.item.deleted} onRepliesChange={update => {
          const currentDiscussion = discussionRef.current
          if (!currentDiscussion || currentDiscussion.id !== discussion.id) return
          const replies = update(currentDiscussion.replies)
          updateDiscussion({ ...currentDiscussion, replies })
          const nextItems = itemsRef.current.map(item => item.id === discussion.id ? { ...item, reply_count: replies.length } : item)
          itemsRef.current = nextItems
          setItems(nextItems)
        }} />}
      </div>}
    </div>
  </main>
}
