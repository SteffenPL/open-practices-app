import { documentSummary } from '../rich/documentSummary'
import { Button } from '../components/ui/button'
import './timeline.css'
import { memo, useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useAppDataSource, useFeedPreviewScenario } from '../data/app-data-source'
import { ArtifactCard, type ArtifactCardItem, PracticeCard, PracticeEditor, type ArtifactSubject, type PracticeItem, type ReplyItem } from './PracticeEditor'
import { DiscussionHeading, PracticeDiscussion } from './PracticePage'
import type { FeedPreviewScenario } from './feed-preview-fixtures'

const FeedPractice = memo(PracticeCard)
const FeedArtifact = memo(ArtifactCard)

type FeedDiscussion = { id: string; item: PracticeItem | null; replies: ReplyItem[]; loading: boolean; error?: string }

type FeedItem = PracticeItem | (ArtifactCardItem & { published_at: string })

export function TimelineFeed() {
  const [searchParams, setSearchParams] = useSearchParams()
  const type = searchParams.get('type')
  const filteredQuestions = type === 'question'
  const filteredPractices = type === 'practice'
  const heading = filteredQuestions ? 'Questions' : filteredPractices ? 'Practices' : 'Feed'
  const dataSource = useAppDataSource()
  const scenario = useFeedPreviewScenario(dataSource)
  const sourceUrl = searchParams.get('source') || undefined
  const aboutId = searchParams.get('about') || undefined
  const parentPracticeId = searchParams.get('parent') || undefined
  const composingQuestion = searchParams.get('compose') === 'question'
  const composingIntent = composingQuestion || searchParams.get('compose') === 'practice'
  const [subjectArtifact, setSubjectArtifact] = useState<ArtifactSubject | null>(null)
  const [parentContext, setParentContext] = useState<PracticeItem | null>(null)
  const [subjectError, setSubjectError] = useState('')
  const [items, setItems] = useState<FeedItem[]>([])
  const itemsRef = useRef<FeedItem[]>([])
  const [loading, setLoading] = useState(true)
  const requestVersion = useRef(0)
  const [error, setError] = useState('')
  const [hasMore, setHasMore] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [discussion, setDiscussion] = useState<FeedDiscussion | null>(null)
  const composing = Boolean(sourceUrl || aboutId || parentPracticeId || composingIntent)
  const discussionRef = useRef<FeedDiscussion | null>(null)
  const discussionRequest = useRef<AbortController | null>(null)
  const composerRef = useRef<HTMLDivElement>(null)
  const closeComposer = useCallback(() => {
    setSearchParams(previous => {
      const next = new URLSearchParams(previous)
      next.delete('source')
      next.delete('about')
      next.delete('parent')
      next.delete('compose')
      return next
    }, { replace: true })
  }, [setSearchParams])
  useEffect(() => {
    if (!parentPracticeId) { setParentContext(null); return }
    const existing = items.find(item => item.id === parentPracticeId)
    if (existing && !("category" in existing)) { setParentContext(existing); return }
    let active = true
    void dataSource.request(`/api/practices/${encodeURIComponent(parentPracticeId)}`, { headers: { Accept: 'application/json' } })
      .then(async response => response.ok ? await response.json() : null)
      .then(payload => { if (active) setParentContext(payload?.item as PracticeItem || null) })
      .catch(() => { if (active) setParentContext(null) })
    return () => { active = false }
  }, [dataSource, parentPracticeId, items])
  useEffect(() => {
    if (!composing || !(sourceUrl || aboutId || parentPracticeId || composingQuestion)) return
    window.setTimeout(() => {
      composerRef.current?.scrollIntoView?.({ block: 'start', behavior: 'smooth' })
      composerRef.current?.focus({ preventScroll: true })
    }, 0)
  }, [composing, sourceUrl, aboutId, parentPracticeId, composingQuestion])
  function updateDiscussion(value: FeedDiscussion | null) {
    discussionRef.current = value
    setDiscussion(value)
  }
  function closeDiscussion(id: string) {
    discussionRequest.current?.abort()
    updateDiscussion(null)
    window.setTimeout(() => {
      const index = itemsRef.current.filter(item => !('category' in item)).findIndex(item => item.id === id)
      document.querySelectorAll<HTMLElement>('.timeline-feed > .practice-card:not(.artifact-card) .practice-replies-link')[index]?.focus()
    }, 0)
  }
  const openDiscussion = useCallback(async (id: string) => {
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
      if (!response.ok) throw new Error(payload.error || 'Could not load comments.')
      if (!controller.signal.aborted && discussionRef.current?.id === id) updateDiscussion({ id, item: payload.item as PracticeItem, replies: (payload.replies ?? []) as ReplyItem[], loading: false })
    } catch (cause) {
      if (!controller.signal.aborted && discussionRef.current?.id === id) updateDiscussion({ id, item: null, replies: [], loading: false, error: cause instanceof Error ? cause.message : 'Could not load comments.' })
    }
  }, [dataSource])
  const removePractice = useCallback((id: string) => {
    itemsRef.current = itemsRef.current.flatMap(entry => {
      if (entry.id === id) return []
      if (!('category' in entry) && entry.accepted_answer?.kind === 'practice' && entry.accepted_answer.id === id) return [{ ...entry, accepted_answer: null }]
      return [entry]
    })
    setItems(itemsRef.current)
  }, [])
  const load = useCallback(async (last?: FeedItem) => {
    const version = last ? requestVersion.current : ++requestVersion.current
    if (last) setLoadingMore(true)
    const params = new URLSearchParams()
    if (last) { params.set('before', last.published_at); params.set('before_id', last.id) }
    if (filteredPractices) params.set('kind', 'practice')
    if (filteredQuestions) params.set('kind', 'question')
    const suffix = params.size ? '?' + params : ''
    try {
      const response = await dataSource.request((filteredPractices || filteredQuestions ? '/api/practices' : '/api/feed') + suffix, { headers: { Accept: 'application/json' } })
      if (!response.ok) throw new Error('Could not load Practices.')
      const payload = await response.json()
      if (version !== requestVersion.current) return
      const page: FeedItem[] = Array.isArray(payload.items) ? payload.items : []
      const nextItems = last ? [...itemsRef.current, ...page] : page
      itemsRef.current = nextItems
      setItems(nextItems)
      setHasMore(payload.has_more === true)
      setError('')
    } catch {
      if (version !== requestVersion.current) return
      setError(`Could not load the ${heading.toLowerCase()}. Try again in a moment.`)
    } finally { if (version === requestVersion.current) { setLoading(false); setLoadingMore(false) } }
  }, [dataSource, heading, filteredPractices, filteredQuestions])
  useEffect(() => { setLoading(true); void load(); updateDiscussion(null) }, [load, scenario])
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
        if (active) setSubjectArtifact({ id: payload.item.id, title: payload.item.title, permalink: payload.item.permalink, removed: false, category: payload.item.category })
      })
      .catch(cause => { if (active) setSubjectError(cause instanceof Error ? cause.message : 'Could not load this artifact.') })
    return () => { active = false }
  }, [aboutId, dataSource])
  function addPublished(item: PracticeItem | ReplyItem) {
    if ('practice_id' in item) return
    if ((filteredQuestions && item.kind !== 'question') || (filteredPractices && item.kind !== 'practice')) return
    const nextItems = [item, ...itemsRef.current]
    itemsRef.current = nextItems
    setItems(nextItems)
  }
  useEffect(() => () => discussionRequest.current?.abort(), [])
  return <div className="timeline-page">
    <div className={`timeline-shell${discussion ? ' has-discussion' : ''}`}>
      <div className="timeline-main">
      {dataSource.mode === 'preview' && <label className="preview-scenario-picker">Example state<select aria-label="Feed example state" value={scenario} onChange={event => dataSource.setScenario(event.target.value as FeedPreviewScenario)}><option value="typical">Typical feed</option><option value="long">Long content</option><option value="empty">Empty feed</option><option value="linked-parent">Practice responding to a Skill</option></select></label>}
      {composing && <div ref={composerRef} tabIndex={-1}>
        {aboutId && !subjectArtifact ? <div><p role={subjectError ? 'alert' : 'status'}>{subjectError || 'Loading artifact…'}</p><Button type="button" variant="outline" onClick={closeComposer}>Cancel</Button></div> : <>
        {parentPracticeId && parentContext && <aside className="practice-parent-preview"><span className="practice-parent-label">Reply to this Practice</span><strong className="practice-parent-title">{parentContext.author.display_name}</strong><div className="practice-parent-excerpt">{documentSummary(parentContext.body)}</div></aside>}
          <PracticeEditor key={subjectArtifact?.id || sourceUrl || parentPracticeId || (composingQuestion ? 'question' : 'blank')} onPublished={item => { addPublished(item); closeComposer() }} onCancel={closeComposer} subjectArtifact={subjectArtifact} sourceUrl={sourceUrl} parentPracticeId={parentPracticeId} kind={composingQuestion ? 'question' : 'practice'} />
        </>}
      </div>}
      <section className="timeline-feed" aria-label={heading}>
        {loading && <p className="timeline-empty" role="status">Loading {heading.toLowerCase()}…</p>}
        {error && <p className="timeline-error" role="alert">{error}</p>}
        {!loading && !error && items.length === 0 && <p className="timeline-empty">{filteredQuestions ? 'No questions yet. Start the conversation.' : filteredPractices ? 'No practices shared yet.' : 'Nothing shared yet.'}</p>}
        {items.map(item => 'category' in item
          ? <FeedArtifact key={item.id} artifact={item} />
          : <FeedPractice key={item.id} item={item} onDeleted={removePractice} onOpenReplies={openDiscussion} repliesOpen={discussion?.id === item.id} />)}
        {hasMore && <Button variant="outline" type="button" disabled={loadingMore} onClick={() => void load(items[items.length - 1])}>{loadingMore ? 'Loading…' : filteredPractices ? 'Load more practices' : 'Load more'}</Button>}
      </section>
      </div>
      {discussion && <div className="feed-discussion-slot">
        {discussion.loading && <aside className="discussion-panel" aria-label="Comments"><DiscussionHeading onClose={() => closeDiscussion(discussion.id)} /><p role="status">Loading comments…</p></aside>}
        {discussion.error && <aside className="discussion-panel" aria-label="Comments"><DiscussionHeading onClose={() => closeDiscussion(discussion.id)} /><p role="alert">{discussion.error}</p></aside>}
        {discussion.item && <PracticeDiscussion focusOnMount id={discussion.id} item={discussion.item} replies={discussion.replies} deleted={discussion.item.deleted} onClose={() => closeDiscussion(discussion.id)} onAcceptedChange={accepted_answer => {
          const nextItems = itemsRef.current.map(entry => entry.id === discussion.id ? { ...entry, accepted_answer } : entry)
          itemsRef.current = nextItems
          setItems(nextItems)
          const currentDiscussion = discussionRef.current
          if (!currentDiscussion || currentDiscussion.id !== discussion.id || !currentDiscussion.item) return
          const updatedItem = { ...currentDiscussion.item, accepted_answer }
          updateDiscussion({ ...currentDiscussion, item: updatedItem })
        }} onRepliesChange={update => {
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
  </div>
}
