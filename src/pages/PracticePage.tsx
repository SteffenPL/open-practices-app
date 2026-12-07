import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { Attribution, PracticeCard, PracticeBody, PracticeEditor, ReactionActions, type PracticeItem, type ReplyItem } from './PracticeEditor'
import { usePublicSession } from '../auth/usePublicSession'

export function PracticePage() {
  const { id = '' } = useParams()
  return <DiscussionPage key={id} id={id} />
}

function DiscussionPage({ id }: { id: string }) {
  const { session } = usePublicSession()
  const [searchParams, setSearchParams] = useSearchParams()
  const [item, setItem] = useState<PracticeItem | null>(null)
  const [replies, setReplies] = useState<ReplyItem[]>([])
  const [children, setChildren] = useState<PracticeItem[]>([])
  const [replyTo, setReplyTo] = useState<string | undefined>(undefined)
  const [showPracticeComposer, setShowPracticeComposer] = useState(false)
  const [state, setState] = useState<'loading' | 'missing' | 'ready' | 'error'>('loading')
  const [editingReply, setEditingReply] = useState<string | null>(null)
  const [actionError, setActionError] = useState('')
  useEffect(() => {
    let active = true
    fetch(`/api/practices/${encodeURIComponent(id)}`, { headers: { Accept: 'application/json' } })
      .then(async response => {
        if (response.status === 404) { if (active) setState('missing'); return }
        if (!response.ok) throw new Error('Request failed')
        const payload = await response.json()
        if (active) { setItem(payload.item as PracticeItem); setReplies(payload.replies ?? []); setChildren(payload.child_practices ?? []); setState('ready') }
      })
      .catch(() => { if (active) setState('error') })
    return () => { active = false }
  }, [id])
  useEffect(() => {
    const target = searchParams.get('reply')
    if (!target || state !== 'ready') return
    if (!replies.some(reply => reply.id === target)) return
    setReplyTo(target)
    window.setTimeout(() => document.getElementById(`reply-${target}`)?.scrollIntoView?.({ block: 'center' }), 0)
  }, [searchParams, state, replies])
  return <main className="timeline-page"><div className="timeline-shell">
    <header className="feed-heading"><h1>Practice</h1><Link to="/">Back to feed</Link></header>
    {state === 'loading' && <p role="status" className="timeline-empty">Loading Practice…</p>}
    {state === 'error' && <p role="alert" className="timeline-error">This Practice could not be loaded.</p>}
    {state === 'missing' && <p className="timeline-empty">Practice not found.</p>}
    {state === 'ready' && item && <>
      {item.parent_permalink && <p className="practice-parent">Response to <Link to={item.parent_permalink.replace('/#', '')}>the parent Practice</Link></p>}
      <PracticeCard key={item.id} item={item} onDeleted={() => setItem({ ...item, body: null, deleted: true })} />
      {!item.deleted && <p className="practice-parent"><a href={`/api/practices/${encodeURIComponent(id)}/context`}>Use in coding session</a></p>}
      {!item.deleted && <div className="practice-response-action"><button type="button" onClick={() => setShowPracticeComposer(value => !value)}>Reply with a practice</button></div>}
      {!item.deleted && showPracticeComposer && <PracticeEditor parentPracticeId={id} onPublished={published => {
        if ('parent_practice_id' in published) setChildren(current => [published, ...current])
        setShowPracticeComposer(false)
      }} />}
      {children.length > 0 && <section aria-label="Practices responding to this one" className="linked-practices"><h2>Practices responding to this one</h2>{children.map(child => <PracticeCard key={child.id} item={child} />)}</section>}
      <section className="discussion" aria-label="Discussion"><h2>Discussion</h2>
        {replies.map(reply => <article className={`discussion-reply${searchParams.get('reply') === reply.id ? ' discussion-reply-target' : ''}`} id={`reply-${reply.id}`} key={reply.id}>
          {reply.reply_to_id && <p className="reply-target">Reply to <Link to={`/practices/${id}?reply=${reply.reply_to_id}`}>an earlier reply</Link></p>}
          <Attribution author={reply.author} editor={reply.editor} publishedAt={reply.published_at} />
          {editingReply === reply.id && reply.body ? <PracticeEditor initialBody={reply.body} editUrl={`/api/practices/${id}/replies/${reply.id}`} onPublished={updated => { if ('practice_id' in updated) setReplies(current => current.map(entry => entry.id === reply.id ? updated : entry)); setEditingReply(null) }} /> : reply.deleted ? <p className="practice-deleted">Reply deleted</p> : <PracticeBody body={reply.body} />}
          <footer><Link to={`/practices/${id}?reply=${reply.id}`}>Link to reply</Link>{!reply.deleted && <button type="button" onClick={() => { setReplyTo(reply.id); setSearchParams({ reply: reply.id }) }}>Reply to this</button>}{(session?.profileId === reply.author.id || session?.ownedProfileIds?.includes(reply.author.id)) && !reply.deleted && <><button type="button" onClick={() => setEditingReply(editingReply === reply.id ? null : reply.id)}>{editingReply === reply.id ? 'Cancel edit' : 'Edit'}</button><button type="button" onClick={async () => { if (!window.confirm('Delete this reply?')) return; const response = await fetch(`/api/practices/${id}/replies/${reply.id}`, { method: 'DELETE', credentials: 'same-origin' }); if (response.ok) setReplies(current => current.map(entry => entry.id === reply.id ? { ...entry, body: null, deleted: true } : entry)); else setActionError('Could not delete this reply.') }}>Delete</button></>}{!reply.deleted && <ReactionActions target="replies" id={reply.id} likeCount={reply.like_count ?? 0} liked={reply.liked_by_me ?? false} />}</footer>
        </article>)}
        {actionError && <p className="composer-error" role="alert">{actionError}</p>}
        {!item.deleted && <PracticeEditor key={replyTo ?? 'discussion'} discussionId={id} replyToId={replyTo} onPublished={published => {
          if ('practice_id' in published) setReplies(current => [...current, published])
          setReplyTo(undefined); setSearchParams({})
        }} />}
      </section>
    </>}
  </div></main>
}
