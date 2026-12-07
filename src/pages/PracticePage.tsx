import { useEffect, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { Attribution, PracticeCard, PracticeBody, PracticeEditor, ReactionActions, type PracticeItem, type ReplyItem } from './PracticeEditor'
import { usePublicSession } from '../auth/usePublicSession'
import { useAppDataSource } from '../data/app-data-source'

export function PracticeDiscussion({ id, replies, deleted = false, focusOnMount = false, onRepliesChange }: { id: string; replies: ReplyItem[]; deleted?: boolean; focusOnMount?: boolean; onRepliesChange: (update: (current: ReplyItem[]) => ReplyItem[]) => void }) {
  const { session } = usePublicSession()
  const dataSource = useAppDataSource()
  const [searchParams, setSearchParams] = useSearchParams()
  const panelRef = useRef<HTMLElement>(null)
  const [editingReply, setEditingReply] = useState<string | null>(null)
  const [actionError, setActionError] = useState('')
  const requestedReplyTo = searchParams.get('reply') || undefined
  // The reply query is shared with feed-level state. Only honor it when the
  // target belongs to this Practice's reply list, so switching feed panels
  // cannot carry a reply target from a different Practice into the composer.
  const replyTo = requestedReplyTo && replies.some(reply => reply.id === requestedReplyTo) ? requestedReplyTo : undefined
  useEffect(() => {
    if (!replyTo || !replies.some(reply => reply.id === replyTo)) return
    window.setTimeout(() => document.getElementById(`reply-${replyTo}`)?.scrollIntoView?.({ block: 'center' }), 0)
  }, [replyTo, replies])
  useEffect(() => {
    if (!focusOnMount || !window.matchMedia || !window.matchMedia('(max-width: 760px)').matches) return
    const panel = panelRef.current
    if (!panel) return
    panel.scrollIntoView?.({ block: 'start' })
    panel.focus({ preventScroll: true })
  }, [focusOnMount, id])
  return <aside ref={panelRef} tabIndex={-1} className="discussion-panel" aria-label="Discussion">
    <section className="discussion">
      <h2>Replies</h2>
      {replies.map(reply => <article className={`discussion-reply${replyTo === reply.id ? ' discussion-reply-target' : ''}`} id={`reply-${reply.id}`} key={reply.id}>
        {reply.reply_to_id && <p className="reply-target">Reply to <Link to={`/practices/${id}?reply=${reply.reply_to_id}`}>an earlier reply</Link></p>}
        <Attribution author={reply.author} editor={reply.editor} publishedAt={reply.published_at} />
        {editingReply === reply.id && reply.body ? <PracticeEditor initialBody={reply.body} editUrl={`/api/practices/${id}/replies/${reply.id}`} onPublished={updated => { if ('practice_id' in updated) onRepliesChange(current => current.map(entry => entry.id === reply.id ? updated : entry)); setEditingReply(null) }} /> : reply.deleted ? <p className="practice-deleted">Reply deleted</p> : <PracticeBody body={reply.body} />}
        <footer><Link to={`/practices/${id}?reply=${reply.id}`}>Link to reply</Link>{!reply.deleted && <button type="button" onClick={() => setSearchParams(previous => { const next = new URLSearchParams(previous); next.set('reply', reply.id); return next })}>Reply to this</button>}{(session?.profileId === reply.author.id || session?.ownedProfileIds?.includes(reply.author.id)) && !reply.deleted && <>{dataSource.mode === 'preview' ? <button type="button" disabled title="Editing is unavailable in preview">Edit</button> : <button type="button" onClick={() => setEditingReply(editingReply === reply.id ? null : reply.id)}>{editingReply === reply.id ? 'Cancel edit' : 'Edit'}</button>}{dataSource.mode === 'preview' ? <button type="button" disabled title="Deletion is unavailable in preview">Delete</button> : <button type="button" onClick={async () => { if (!window.confirm('Delete this reply?')) return; const response = await dataSource.request(`/api/practices/${id}/replies/${reply.id}`, { method: 'DELETE', credentials: 'same-origin' }); if (response.ok) onRepliesChange(current => current.map(entry => entry.id === reply.id ? { ...entry, body: null, deleted: true } : entry)); else setActionError('Could not delete this reply.') }}>Delete</button>}</>}{!reply.deleted && <ReactionActions target="replies" id={reply.id} likeCount={reply.like_count ?? 0} liked={reply.liked_by_me ?? false} />}</footer>
      </article>)}
      {actionError && <p className="composer-error" role="alert">{actionError}</p>}
      {!deleted && <PracticeEditor key={replyTo ?? 'discussion'} discussionId={id} replyToId={replyTo} onPublished={published => {
        if ('practice_id' in published) onRepliesChange(current => [...current, published])
        setSearchParams(previous => { const next = new URLSearchParams(previous); next.delete('reply'); return next })
      }} />}
    </section>
  </aside>
}

export function PracticePage() {
  const { id = '' } = useParams()
  return <DiscussionPage key={id} id={id} />
}

function DiscussionPage({ id }: { id: string }) {
  const dataSource = useAppDataSource()
  const [item, setItem] = useState<PracticeItem | null>(null)
  const [replies, setReplies] = useState<ReplyItem[]>([])
  const [children, setChildren] = useState<PracticeItem[]>([])
  const [showPracticeComposer, setShowPracticeComposer] = useState(false)
  const [state, setState] = useState<'loading' | 'missing' | 'ready' | 'error'>('loading')
  useEffect(() => {
    let active = true
    dataSource.request(`/api/practices/${encodeURIComponent(id)}`, { headers: { Accept: 'application/json' } })
      .then(async response => {
        if (response.status === 404) { if (active) setState('missing'); return }
        if (!response.ok) throw new Error('Request failed')
        const payload = await response.json()
        if (active) { setItem(payload.item as PracticeItem); setReplies(payload.replies ?? []); setChildren(payload.child_practices ?? []); setState('ready') }
      })
      .catch(() => { if (active) setState('error') })
    return () => { active = false }
  }, [id, dataSource])
  return <main className="timeline-page"><div className="timeline-shell practice-detail-shell">
    <header className="feed-heading"><h1>Practice</h1><Link to="/">Back to feed</Link></header>
    {state === 'loading' && <p role="status" className="timeline-empty">Loading Practice…</p>}
    {state === 'error' && <p role="alert" className="timeline-error">This Practice could not be loaded.</p>}
    {state === 'missing' && <p className="timeline-empty">Practice not found.</p>}
    {state === 'ready' && item && <div className="practice-detail-layout">
      <div className="practice-detail-content">
        {item.parent_permalink && <p className="practice-parent">Response to <Link to={item.parent_permalink.replace('/#', '')}>the parent Practice</Link></p>}
        <PracticeCard key={item.id} item={item} showReplies={false} onDeleted={() => setItem({ ...item, body: null, deleted: true })} />
        {!item.deleted && <p className="practice-parent">{dataSource.mode === 'preview' ? <span className="muted" aria-disabled="true">Use in coding session (unavailable in preview)</span> : <a href={`/api/practices/${encodeURIComponent(id)}/context`}>Use in coding session</a>}</p>}
        {!item.deleted && <div className="practice-response-action"><button type="button" onClick={() => setShowPracticeComposer(value => !value)}>Reply with a practice</button></div>}
        {!item.deleted && showPracticeComposer && <PracticeEditor parentPracticeId={id} onPublished={published => {
          if ('parent_practice_id' in published) setChildren(current => [published, ...current])
          setShowPracticeComposer(false)
        }} />}
        {children.length > 0 && <section aria-label="Practices responding to this one" className="linked-practices"><h2>Practices responding to this one</h2>{children.map(child => <PracticeCard key={child.id} item={child} />)}</section>}
      </div>
      <PracticeDiscussion id={id} replies={replies} deleted={item.deleted} onRepliesChange={setReplies} />
    </div>}
  </div></main>
}
