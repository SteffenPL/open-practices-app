import { CircleCheck, X } from 'lucide-react'
import { Button } from '../components/ui/button'
import { useEffect, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { Attribution, PracticeCard, PracticeBody, PracticeEditor, ReactionActions, type PracticeItem, type ReplyItem } from './PracticeEditor'
import { usePublicSession } from '../auth/usePublicSession'
import { useAppDataSource } from '../data/app-data-source'
import { ShareLink } from '../components/ShareLink'

const acceptedAnswerMutations = new Set<string>()

export function DiscussionHeading({ onClose }: { onClose: () => void }) {
  return <header className="discussion-panel-heading">
    <h2>Comments</h2>
    <Button variant="outline" type="button" aria-label="Close comments" title="Close comments" onClick={onClose}>
      <X size={16} aria-hidden="true" />
    </Button>
  </header>
}

export function CommentCard({ comment, articleId, artifact = false, question, accepted = false, onAcceptedChange, onChange, onComment }: { comment: ReplyItem; articleId: string; artifact?: boolean; question?: PracticeItem; accepted?: boolean; onAcceptedChange?: (value: PracticeItem['accepted_answer']) => void; onChange?: (comment: ReplyItem) => void; onComment?: (id: string) => void }) {
  const { session } = usePublicSession()
  const dataSource = useAppDataSource()
  const [searchParams] = useSearchParams()
  const [current, setCurrent] = useState(comment)
  const [editingReply, setEditingReply] = useState<string | null>(null)
  const [actionError, setActionError] = useState('')
  useEffect(() => setCurrent(comment), [comment])
  const articlePath = `/${artifact ? 'artifacts' : 'practices'}/${encodeURIComponent(articleId)}`
  const commentsEndpoint = `/api/${artifact ? 'artifacts' : 'practices'}/${encodeURIComponent(articleId)}/${artifact ? 'comments' : 'replies'}`
  const editUrl = `${commentsEndpoint}/${encodeURIComponent(current.id)}`
  const isOwner = session?.signedIn && (session.profileId === current.author.id || session.ownedProfileIds?.includes(current.author.id))
  const editableOwner = Boolean(isOwner && !current.deleted && dataSource.mode !== 'preview')
  const ownerActions = isOwner && !current.deleted ? <>{editableOwner && <button type="button" onClick={() => setEditingReply(editingReply === current.id ? null : current.id)}>{editingReply === current.id ? 'Cancel edit' : 'Edit'}</button>}
    {dataSource.mode === 'preview'
      ? <button type="button" disabled title="Deletion is unavailable in preview">Delete</button>
      : <button type="button" onClick={async () => {
        if (!window.confirm('Delete this comment?')) return
        const response = await dataSource.request(editUrl, { method: 'DELETE', credentials: 'same-origin' })
        if (response.ok) {
          const deletedComment = { ...current, body: null, deleted: true }
          setCurrent(deletedComment)
          onChange?.(deletedComment)
        }
        else setActionError('Could not delete this comment.')
      }}>Delete</button>}</> : null
  const commentId = `${artifact ? 'artifact-comment' : 'reply'}-${current.id}`
  const commentHref = `${articlePath}?comment=${encodeURIComponent(current.id)}`
  return <article className={`discussion-reply${searchParams.get('reply') === current.id || searchParams.get('comment') === current.id ? ' discussion-reply-target' : ''}`} id={commentId}>
    {current.reply_to_id && <p className="reply-target">Comment on <Link to={`${articlePath}?reply=${encodeURIComponent(current.reply_to_id)}`}>an earlier comment</Link></p>}
    <Attribution author={current.author} editor={current.editor} publishedAt={current.published_at} permalink={commentHref} permalinkLabel="Link to comment" actions={ownerActions} />
    {editingReply === current.id && editableOwner && current.body ? <PracticeEditor initialBody={current.body} editUrl={editUrl} onPublished={updated => {
      if ('practice_id' in updated || 'artifact_id' in updated) {
        setCurrent(updated as ReplyItem)
        onChange?.(updated as ReplyItem)
      }
      setEditingReply(null)
    }} /> : current.deleted ? <p className="practice-deleted">Comment deleted</p> : <PracticeBody body={current.body} />}
    {!current.deleted && <footer><ReactionActions target="replies" id={current.id} likeCount={current.like_count ?? 0} liked={current.liked_by_me ?? false} />{question && onAcceptedChange && <AcceptedAnswerButton question={question} kind="comment" answerId={current.id} accepted={accepted} onAcceptedChange={onAcceptedChange} />}{onComment
      ? <button type="button" onClick={() => onComment(current.id)}>Comment on this</button>
      : <Link to={`${articlePath}?reply=${encodeURIComponent(current.id)}`}>Comment on this</Link>}<ShareLink href={`${artifact ? `/artifacts/${encodeURIComponent(articleId)}` : `/practices/${encodeURIComponent(articleId)}`}?comment=${encodeURIComponent(current.id)}`} label="Share" ariaLabel="Share comment" /></footer>}
    {actionError && <p className="composer-error" role="alert">{actionError}</p>}
  </article>
}

function AcceptedAnswerButton({ question, kind, answerId, accepted, onAcceptedChange }: { question: PracticeItem; kind: 'comment' | 'practice'; answerId: string; accepted: boolean; onAcceptedChange: (value: PracticeItem['accepted_answer']) => void }) {
  const { session } = usePublicSession()
  const dataSource = useAppDataSource()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const owner = dataSource.mode !== 'preview' && session?.signedIn && (session.profileId === question.author.id || session.ownedProfileIds?.includes(question.author.id))
  if (question.kind !== 'question' || question.deleted) return null
  if (!owner) return accepted ? <span className="accepted-answer-icon" role="img" aria-label="Accepted answer" title="Accepted answer"><CircleCheck size={16} aria-hidden="true" /></span> : null
  async function update(next: PracticeItem['accepted_answer']) {
    if (acceptedAnswerMutations.has(question.id)) return
    acceptedAnswerMutations.add(question.id)
    setBusy(true); setError('')
    try {
      const response = await dataSource.request(`/api/practices/${encodeURIComponent(question.id)}/accepted-answer`, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(next ? next : { kind: null, id: null }) })
      if (!response.ok) throw new Error('Could not update the accepted answer.')
      const payload = await response.json()
      onAcceptedChange(payload.accepted_answer ?? null)
    } catch { setError('Could not update the accepted answer.') }
    finally { acceptedAnswerMutations.delete(question.id); setBusy(false) }
  }
  return <span className="accepted-answer-control"><Button variant="ghost" size="icon" type="button" disabled={busy} aria-label={accepted ? 'Clear accepted answer' : 'Accept answer'} aria-pressed={accepted} title={accepted ? 'Clear accepted answer' : 'Accept answer'} onClick={() => void update(accepted ? null : { kind, id: answerId })}><CircleCheck size={17} aria-hidden="true" /></Button>{error && <span role="alert">{error}</span>}</span>
}

export function PracticeDiscussion({ id, replies, item, deleted = false, artifact = false, showOriginal = true, focusOnMount = false, onClose, onRepliesChange, onAcceptedChange }: { id: string; replies: ReplyItem[]; item?: PracticeItem; deleted?: boolean; artifact?: boolean; showOriginal?: boolean; focusOnMount?: boolean; onClose?: () => void; onRepliesChange: (update: (current: ReplyItem[]) => ReplyItem[]) => void; onAcceptedChange?: (value: PracticeItem['accepted_answer']) => void }) {
  const panelRef = useRef<HTMLElement>(null)
  const [searchParams, setSearchParams] = useSearchParams()
  const [closed, setClosed] = useState(false)
  const openFromUrl = searchParams.get('comments') === '1' || searchParams.has('reply') || searchParams.has('comment')
  useEffect(() => {
    if (openFromUrl) setClosed(false)
  }, [openFromUrl])
  const requestedReplyTo = searchParams.get('reply') || undefined
  const requestedComment = searchParams.get('comment') || undefined
  // The reply query is shared with feed-level state. Only honor it when the
  // target belongs to this Practice's reply list, so switching feed panels
  // cannot carry a reply target from a different Practice into the composer.
  const replyTo = requestedReplyTo && replies.some(reply => reply.id === requestedReplyTo) ? requestedReplyTo : undefined
  useEffect(() => {
    const target = requestedComment || replyTo
    if (!target || !replies.some(reply => reply.id === target)) return
    window.setTimeout(() => document.getElementById(`${artifact ? 'artifact-comment' : 'reply'}-${target}`)?.scrollIntoView?.({ block: 'center' }), 0)
  }, [requestedComment, replyTo, replies, artifact])
  useEffect(() => {
    if (searchParams.get('comments') !== '1' && !searchParams.has('reply') && !searchParams.has('comment')) return
    const panel = panelRef.current
    if (!panel) return
    window.setTimeout(() => panel.focus({ preventScroll: true }), 0)
  }, [searchParams, replies.length])
  useEffect(() => {
    if (!focusOnMount || !window.matchMedia || !window.matchMedia('(max-width: 760px)').matches) return
    const panel = panelRef.current
    if (!panel) return
    panel.focus({ preventScroll: true })
  }, [focusOnMount, id])
  const mobileCollapsed = !onClose && !openFromUrl
  return <aside ref={panelRef} id="discussion-panel" tabIndex={-1} className={`discussion-panel${closed ? ' discussion-panel-closed' : mobileCollapsed ? ' discussion-panel-mobile-collapsed' : ''}`} aria-label="Comments">
    <DiscussionHeading onClose={() => {
      if (onClose) onClose()
      else {
        setClosed(true)
        setSearchParams(previous => { const next = new URLSearchParams(previous); next.delete('comments'); next.delete('reply'); next.delete('comment'); return next })
        window.setTimeout(() => document.querySelector<HTMLElement>(artifact ? '.artifact-card .practice-replies-link' : '.practice-detail-content .practice-replies-link')?.focus(), 0)
      }
    }} />
    <section className="discussion">
      {!artifact && showOriginal && item && <div className="discussion-original"><Attribution author={item.author} editor={item.editor} publishedAt={item.published_at} contentType={item.kind || 'practice'} /><div className="practice-card-content"><PracticeBody body={item.body} /></div></div>}
      {replies.map(reply => <CommentCard key={reply.id} comment={reply} articleId={id} artifact={artifact} question={!deleted && item?.kind === 'question' ? item : undefined} accepted={item?.accepted_answer?.kind === 'comment' && item.accepted_answer.id === reply.id} onAcceptedChange={onAcceptedChange} onChange={update => {
        onRepliesChange(current => current.map(entry => entry.id === update.id ? update : entry))
        if (update.deleted && item?.accepted_answer?.kind === 'comment' && item.accepted_answer.id === update.id) onAcceptedChange?.(null)
      }} onComment={commentId => setSearchParams(previous => { const next = new URLSearchParams(previous); next.delete('comment'); next.set('reply', commentId); return next })} />)}
      {!deleted && <PracticeEditor key={replyTo ?? 'discussion'} discussionId={artifact ? undefined : id} commentArtifactId={artifact ? id : undefined} replyToId={replyTo} onPublished={published => {
        if ('practice_id' in published || 'artifact_id' in published) onRepliesChange(current => [...current, published as ReplyItem])
        setSearchParams(previous => { const next = new URLSearchParams(previous); next.set('comments', '1'); next.delete('reply'); next.delete('comment'); return next })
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
  const [searchParams, setSearchParams] = useSearchParams()
  const [item, setItem] = useState<PracticeItem | null>(null)
  const [replies, setReplies] = useState<ReplyItem[]>([])
  const [children, setChildren] = useState<PracticeItem[]>([])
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
    <header className="feed-heading"><h1>{item?.kind === 'question' ? 'Question' : 'Practice'}</h1><Link to="/feed">Back to feed</Link></header>
    {state === 'loading' && <p role="status" className="timeline-empty">Loading Practice…</p>}
    {state === 'error' && <p role="alert" className="timeline-error">This Practice could not be loaded.</p>}
    {state === 'missing' && <p className="timeline-empty">Practice not found.</p>}
    {state === 'ready' && item && <div className="practice-detail-layout">
      <div className="practice-detail-content">
        <PracticeCard key={item.id} item={item} commentCountOverride={replies.length} initialEditing={searchParams.get('edit') === '1'} onEditingChange={editing => setSearchParams(previous => { const next = new URLSearchParams(previous); if (editing) next.set('edit', '1'); else next.delete('edit'); return next })} onDeleted={() => setItem({ ...item, body: null, deleted: true })} />
        {!item.deleted && <p className="practice-parent">{dataSource.mode === 'preview' ? <span className="muted" aria-disabled="true">Use in coding session (unavailable in preview)</span> : <a href={`/api/practices/${encodeURIComponent(id)}/context`}>Use in coding session</a>}</p>}
        {children.length > 0 && <section aria-label="Replies" className="linked-practices"><h2>Replies</h2>{children.map(child => <PracticeCard key={child.id} item={child} onDeleted={() => {
          if (item.accepted_answer?.kind === 'practice' && item.accepted_answer.id === child.id) {
            setItem(current => current ? { ...current, accepted_answer: null } : current)
          }
        }} footerActions={item.kind === 'question' && !item.deleted ? <AcceptedAnswerButton question={item} kind="practice" answerId={child.id} accepted={item.accepted_answer?.kind === 'practice' && item.accepted_answer.id === child.id} onAcceptedChange={accepted_answer => setItem(current => current ? { ...current, accepted_answer } : current)} /> : null} />)}</section>}
      </div>
      <PracticeDiscussion id={id} item={item} showOriginal={false} replies={replies} deleted={item.deleted} onRepliesChange={setReplies} onAcceptedChange={accepted_answer => setItem(current => current ? { ...current, accepted_answer } : current)} />
    </div>}
  </div></main>
}
