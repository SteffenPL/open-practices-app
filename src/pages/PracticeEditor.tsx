import { documentSummary } from '../rich/documentSummary'
import { ShareLink } from '../components/ShareLink'
import { AgentIcons, AgentPicker } from '../components/Agents'
import { ArtifactMetadata } from '../components/ArtifactMetadata'
import { Button } from '../components/ui/button'
import { CircleCheck } from 'lucide-react'
import { BotAvatar } from '../components/ui/bot-avatar'
import { Avatar } from '../components/ui/avatar'
import { notifyProfileActivity } from './useProfileRevision'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { LexicalComposer } from '@lexical/react/LexicalComposer'
import { RichTextPlugin } from '@lexical/react/LexicalRichTextPlugin'
import { ContentEditable } from '@lexical/react/LexicalContentEditable'
import { HistoryPlugin } from '@lexical/react/LexicalHistoryPlugin'
import { OnChangePlugin } from '@lexical/react/LexicalOnChangePlugin'
import { useLexicalComposerContext } from '@lexical/react/LexicalComposerContext'
import { CodeNode } from '@lexical/code'
import { HorizontalRuleNode } from '@lexical/react/LexicalHorizontalRuleNode'
import { ListItemNode, ListNode } from '@lexical/list'
import { HeadingNode, QuoteNode } from '@lexical/rich-text'
import { $getRoot, IS_BOLD, IS_CODE, IS_ITALIC, IS_STRIKETHROUGH, IS_UNDERLINE, TextNode, type EditorState, type LexicalEditor } from 'lexical'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'
import { useAppDataSource } from '../data/app-data-source'
import { RichDocument } from '../rich/RichContent'
import { PracticeEditorToolbar } from './PracticeEditorToolbar'
import { EditorLinksPlugin } from '../rich/EditorLinksPlugin'
import { ArtifactCitationPlugin } from '../rich/ArtifactCitationPlugin'
import { artifactCitationId, ARTIFACT_CITATION_TITLE, PENDING_ARTIFACT_CITATION_TITLE, isGeneratedArtifactLabel, preserveAuthoredCitationLabels } from '../rich/artifactCitationLabels'
import { $isLinkNode } from '@lexical/link'
import { richNodes, richTheme } from '../rich/nodes'
import { ArrowRight } from 'lucide-react'

const config = { namespace: 'OpenPractices', theme: richTheme, nodes: [...richNodes, CodeNode, HorizontalRuleNode, ListNode, ListItemNode, QuoteNode], onError(error: Error) { console.error('Could not render Practice content', error) } }

function hasPendingArtifactCitation(state: EditorState | null): boolean {
  return Boolean(state?.read(() => $getRoot().getAllTextNodes().some(text => {
    const parent = text.getParent()
    return $isLinkNode(parent) && Boolean(parent.getTitle()?.startsWith(PENDING_ARTIFACT_CITATION_TITLE))
  })))
}

function BodyStatePlugin({ onChange, onEditor, onInitialCitations }: { onChange: (state: EditorState) => void; onEditor: (editor: LexicalEditor) => void; onInitialCitations: (labels: Map<string, {id:string;label:string;fragments:Array<{text:string;format:number}>}>) => void }) {
  const [editor] = useLexicalComposerContext()
  useEffect(() => {
    const formats = IS_BOLD | IS_CODE | IS_ITALIC | IS_STRIKETHROUGH | IS_UNDERLINE
    const removeTextTransform = editor.registerNodeTransform(TextNode, node => {
      if (node.getStyle()) node.setStyle('')
      if (node.getFormat() & ~formats) node.setFormat(node.getFormat() & formats)
    })
    const removeHeadingTransform = editor.registerNodeTransform(HeadingNode, node => {
      if (!['h1', 'h2', 'h3'].includes(node.getTag())) node.setTag('h3')
    })
    return () => { removeTextTransform(); removeHeadingTransform() }
  }, [editor])
  useEffect(() => {
    const labels = new Map<string, {id:string;label:string;fragments:Array<{text:string;format:number}>}>()
    editor.getEditorState().read(() => {
      const seen = new Set<string>()
      for (const text of $getRoot().getAllTextNodes()) {
        const link = text.getParent()
        if (!$isLinkNode(link) || seen.has(link.getKey()) || link.getTitle() !== ARTIFACT_CITATION_TITLE) continue
        seen.add(link.getKey())
        const id = artifactCitationId(link.getURL())
        const label = link.getTextContent()
        if (id && isGeneratedArtifactLabel(label)) {
          const fragments = link.getChildren().filter((child): child is TextNode => child instanceof TextNode)
            .map(child => ({ text: child.getTextContent(), format: child.getFormat() }))
          labels.set(link.getKey(), { id, label, fragments })
        }
      }
    })
    onInitialCitations(labels)
  }, [editor, onInitialCitations])
  onEditor(editor)
  useEffect(() => { onChange(editor.getEditorState()) }, [editor, onChange])
  return <OnChangePlugin onChange={(state) => onChange(state)} />
}

export function PracticeEditor({ initialAgents, onPublished, discussionId, replyToId, commentArtifactId, parentPracticeId, subjectArtifact, sourceUrl, initialBody, editUrl, artifactCategory, artifactTitle, artifactDescription, artifactReaderDescription, artifactSource, artifactPracticeIds, requireLocalInstructions, awaitingSourceSelection, onCancel, onArtifactSaved, kind = 'practice' }: { initialAgents?: string[]; onPublished: (item: PracticeItem | ReplyItem) => void; discussionId?: string; replyToId?: string; commentArtifactId?: string; parentPracticeId?: string; subjectArtifact?: ArtifactSubject | null; sourceUrl?: string; initialBody?: Record<string, unknown>; editUrl?: string; artifactCategory?: 'skill'|'bundle'; artifactTitle?: string; artifactDescription?: string; artifactReaderDescription?: string; artifactSource?: string; artifactPracticeIds?: string[]; requireLocalInstructions?: boolean; awaitingSourceSelection?: boolean; onCancel?: () => void; onArtifactSaved?: (item: {id:string;slug:string;title:string;category:string})=>void; kind?: 'practice' | 'question' }) {
  const { session } = usePublicSession()
  const dataSource = useAppDataSource()
  const [state, setState] = useState<EditorState | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const editorRef = useRef<LexicalEditor | null>(null)
  const initialCitationLabels = useRef(new Map<string, {id:string;label:string;fragments:Array<{text:string;format:number}>}>())
  const saveInitialCitations = useCallback((labels: Map<string, {id:string;label:string;fragments:Array<{text:string;format:number}>}>) => { initialCitationLabels.current = labels }, [])
  const [agents, setAgents] = useState(initialAgents ?? [])
  const isComment = Boolean(discussionId || commentArtifactId || editUrl?.includes('/replies/') || editUrl?.includes('/comments/'))
  const agentFields = !isComment && (agents.length || initialAgents?.length) ? { agents } : {}
  const replying = Boolean(discussionId || commentArtifactId)
  const safeSource = (() => {
    try { const url = new URL(sourceUrl || ''); return url.protocol === 'https:' && url.hostname === 'github.com' ? url.href : undefined }
    catch { return undefined }
  })()
  const sourceConfig = safeSource ? {
    ...config,
    editorState: JSON.stringify({ root: { children: [{ children: [{ children: [{ detail: 0, format: 0, mode: 'normal', style: '', text: safeSource, type: 'text', version: 1 }], direction: null, format: '', indent: 0, type: 'link', version: 1, url: safeSource, rel: null, target: null, title: null }], direction: null, format: '', indent: 0, type: 'paragraph', version: 1 }], direction: null, format: '', indent: 0, type: 'root', version: 1 } }),
  } : config
  const initialConfig = initialBody ? { ...config, editorState: JSON.stringify(initialBody) } : sourceConfig
  const pendingArtifactCitation = hasPendingArtifactCitation(state)
  const signInUrl = (() => {
    if (subjectArtifact) return `/auth/google/start?about=${encodeURIComponent(subjectArtifact.id)}`
    if (parentPracticeId) return `/auth/google/start?parent=${encodeURIComponent(parentPracticeId)}`
    if (replying) return '/auth/google/start'
    if (kind === 'question') return '/auth/google/start?compose=question'
    if (kind === 'practice') return '/auth/google/start?compose=practice'
    return '/auth/google/start'
  })()
  async function publish() {
    if (!session?.signedIn || awaitingSourceSelection) return
    const currentState = editorRef.current?.getEditorState() ?? state
    if (!currentState) return
    if (hasPendingArtifactCitation(currentState)) {
      setError('Wait for the artifact link to finish resolving before publishing.')
      return
    }
    if (requireLocalInstructions && !currentState.read(() => $getRoot().getTextContent().trim())) {
      setError('Write instructions for this Skill before publishing.')
      return
    }
    const body = currentState.toJSON()
    const editorLinks = currentState.read(() => {
      const links: {key:string;id:string|null;title:string|null;label:string;authoredLabel?:string;authoredFragments?:Array<{text:string;format:number}>}[] = []
      const seen = new Set<string>()
      for (const text of $getRoot().getAllTextNodes()) {
        const link = text.getParent()
        if (!$isLinkNode(link) || seen.has(link.getKey())) continue
        seen.add(link.getKey())
        const id = artifactCitationId(link.getURL())
        const initial = initialCitationLabels.current.get(link.getKey())
        links.push({key:link.getKey(),id,title:link.getTitle(),label:link.getTextContent(),authoredLabel:initial?.id===id?initial.label:undefined,authoredFragments:initial?.id===id?initial.fragments:undefined})
      }
      return links
    })
    const persistedBody = !artifactCategory && editUrl && initialBody ? preserveAuthoredCitationLabels(body as unknown as Record<string, unknown>, editorLinks) : body
    setBusy(true); setError('')
    try {
      const response = await dataSource.request(artifactCategory ? (editUrl || '/api/artifacts') : editUrl || (commentArtifactId ? `/api/artifacts/${commentArtifactId}/comments` : replying ? `/api/practices/${discussionId}/replies` : '/api/practices'), {
        method: editUrl ? 'PATCH' : 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(artifactCategory ? { ...agentFields, category: artifactCategory, title: artifactTitle, description: artifactDescription, readerDescription: artifactReaderDescription ?? '', instructions: JSON.stringify(body), sourceUrl: artifactSource, ...(artifactCategory === 'bundle' ? { practiceIds: artifactPracticeIds ?? [] } : {}) } : editUrl ? { ...agentFields, body: persistedBody } : commentArtifactId ? { body, reply_to_id: replyToId ?? null } : replying ? { body, reply_to_id: replyToId ?? null } : { ...agentFields, body, kind, parent_practice_id: parentPracticeId ?? null, subject_artifact_id: subjectArtifact?.id ?? null }),
      })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.error || 'Could not publish this Practice.')
      if (artifactCategory) onArtifactSaved?.(payload.item)
      else onPublished(payload.item as PracticeItem | ReplyItem)
      setState(null)
      editorRef.current?.update(() => $getRoot().clear())
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not publish this Practice.')
    } finally { setBusy(false) }
  }
  return <section className="practice-composer" aria-label={artifactCategory ? `Write a ${artifactCategory}` : replying ? 'Write a comment' : kind === 'question' ? 'Ask the community' : 'Write a Practice'}>
    <h2>{artifactCategory === 'bundle' ? 'How should an agent recreate this bundle?' : artifactCategory ? (artifactSource && !requireLocalInstructions ? 'Local instructions (optional)' : 'Instructions for the agent') : replying ? (replyToId ? 'Reply to comment' : 'Add a comment') : kind === 'question' ? 'Ask the community' : 'Share a practice'}</h2>
    {subjectArtifact && <p className="practice-subject">Reply to: {subjectArtifact.category && <span className={`artifact-kind-badge artifact-kind-${subjectArtifact.category}`}>{subjectArtifact.category === 'skill' ? 'Skill' : 'Bundle'}</span>} <a href={subjectArtifact.permalink}>{subjectArtifact.title}</a></p>}
    {!session?.signedIn && <>
      <p className="composer-signin"><a href={signInUrl}>Sign in</a> to {replying ? 'comment' : kind === 'question' ? 'ask the community' : 'share what works for you'}.</p>
      {onCancel && <div className="composer-actions"><Button variant="outline" type="button" onClick={onCancel}>Cancel</Button></div>}
    </>}
    {session?.signedIn && <>
      <LexicalComposer key={editUrl || (initialBody ? 'initial-body' : safeSource || 'blank')} initialConfig={initialConfig}>
        <div className="practice-editor-wrap">
          <PracticeEditorToolbar>
          <RichTextPlugin contentEditable={<ContentEditable className="practice-editor" aria-label={artifactCategory === 'bundle' ? 'Bundle creation prompt' : artifactCategory ? 'Instructions for the agent' : kind === 'question' ? 'Question text' : 'Practice text'} />} placeholder={<div className="practice-editor-placeholder">{artifactCategory === 'bundle' ? 'How should an agent recreate this bundle?' : artifactCategory ? 'Write the instructions for this skill…' : replying ? 'Write a comment…' : kind === 'question' ? 'What would you like help figuring out?' : 'A sentence is enough to get started…'}</div>} ErrorBoundary={({ children }) => <>{children}</>} />
          </PracticeEditorToolbar>
          <EditorLinksPlugin />
          <ArtifactCitationPlugin />
          <HistoryPlugin />
          <BodyStatePlugin onChange={setState} onEditor={(editor) => { editorRef.current = editor }} onInitialCitations={saveInitialCitations} />
        </div>
      </LexicalComposer>
      {!isComment && <AgentPicker agents={agents} onChange={setAgents} />}
      <div className="composer-actions"><span>{pendingArtifactCitation ? 'Resolving artifact link…' : artifactCategory ? '' : editUrl ? 'Edits keep the original publication time.' : 'Mentioning a tool? Paste its URL.'}</span>{onCancel && <Button variant="outline" type="button" onClick={onCancel}>Cancel</Button>}<Button type="button" onClick={publish} disabled={busy || pendingArtifactCitation || awaitingSourceSelection}>{busy ? (editUrl ? 'Saving…' : 'Publishing…') : artifactCategory ? (editUrl ? 'Save changes' : 'Publish artifact') : editUrl ? 'Save changes' : replying ? 'Post comment' : kind === 'question' ? 'Publish question' : 'Publish practice'}</Button></div>
      {error && <p className="composer-error" role="alert">{error}</p>}
    </>}
  </section>
}

export interface PracticeItem {
  agents?: string[]
  bundle_links?: { id: string; title: string; permalink: string }[]
  id: string
  body: Record<string, unknown> | null
  deleted?: boolean
  published_at: string
  edit_until?: string | null
  updated_at?: string
  permalink: string
  parent_practice_id?: string | null
  parent_permalink?: string | null
  parent_preview?: { title?: string; body?: Record<string, unknown> | null; permalink?: string; kind?: string } | null
  subject?: ArtifactSubject | null
  author: ContributorIdentity
  editor?: ContributorIdentity | null
  like_count?: number
  liked_by_me?: boolean
  use_count?: number
  used_by_me?: boolean
  used_at?: string | null
  reply_count?: number
  kind?: 'practice' | 'question'
  accepted_answer?: { kind: 'comment' | 'practice'; id: string } | null
}

export interface ArtifactSubject {
  id: string
  title: string
  permalink: string
  removed: boolean
  category?: 'skill' | 'bundle'
}

export interface ReplyItem {
  id: string
  practice_id: string | null
  artifact_id?: string | null
  body: Record<string, unknown> | null
  deleted?: boolean
  published_at: string
  edit_until?: string | null
  updated_at?: string
  permalink: string
  reply_to_id: string | null
  author: ContributorIdentity
  editor?: ContributorIdentity | null
  like_count?: number
  liked_by_me?: boolean
}

export interface ContributorIdentity {
  id: string
  type?: 'human' | 'bot'
  is_bot?: boolean
  display_name: string
  picture_url?: string | null
  profile_url?: string
  bot_id?: string
  owner?: { id: string; display_name: string; picture_url?: string | null; profile_url?: string }
}

function ActorAvatar({ person }: { person: ContributorIdentity }) {
  return person.is_bot
      ? <BotAvatar className="practice-avatar" name={person.display_name} pictureUrl={person.picture_url}
          ownerName={person.owner?.display_name} ownerPictureUrl={person.owner?.picture_url} />
      : <Avatar className="practice-avatar" src={person.picture_url} name={person.display_name} />
}

function ActorIdentity({ person }: { person: ContributorIdentity }) {
  const ownerName = person.owner?.display_name || 'profile owner'
  const fullName = person.is_bot ? `${person.display_name} (by ${ownerName})` : person.display_name
  return <Link className="byline-name" title={fullName} aria-label={fullName} to={person.profile_url?.replace('/#', '') || `/profile/${person.id}`}>{person.display_name}</Link>
}

function compactDate(value: string): string {
  const date = new Date(value)
  if (!Number.isFinite(date.getTime())) return value
  const hour = date.getHours() % 12 || 12
  const minute = String(date.getMinutes()).padStart(2, '0')
  const suffix = date.getHours() < 12 ? 'AM' : 'PM'
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')} ${hour}:${minute} ${suffix}`
}

export function Attribution({ author, editor, publishedAt, permalink, permalinkLabel, actions, trailing, contentType, status }: { author: ContributorIdentity; editor?: ContributorIdentity | null; publishedAt?: string; permalink?: string; permalinkLabel?: string; actions?: ReactNode; trailing?: ReactNode; contentType?: 'practice' | 'question' | 'skill' | 'bundle'; status?: ReactNode }) {
  const timestamp = publishedAt ? <time className="byline-time" dateTime={publishedAt} title={new Date(publishedAt).toLocaleString()}>{compactDate(publishedAt)}</time> : null
  const typeLabel = contentType ? contentType[0].toUpperCase() + contentType.slice(1) : null
  return <header className="practice-byline">
    <ActorAvatar person={author} />
    <div className="byline-details">
      <span className="byline-primary">
        {typeLabel && <span className="content-kind-group"><span className={`content-kind-badge content-kind-${contentType} artifact-kind-badge artifact-kind-${contentType}`}>{typeLabel}</span>{status}</span>}
        <span className="byline-author">
          <ActorIdentity person={author} />
          {author.is_bot && <span className="byline-owner">(by <Link title={author.owner?.display_name || 'profile owner'} to={author.owner?.profile_url?.replace('/#', '') || `/profile/${author.owner?.id || author.id}`}>{author.owner?.display_name || 'profile owner'}</Link>)</span>}
        </span>
        {editor && <Link className="edited-by" title={`Edited by ${editor.display_name}`} aria-label={`Edited by ${editor.display_name}`} to={editor.profile_url?.replace('/#', '') || `/profile/${editor.id}`}><span className="edited-by-label">edited by</span><ActorAvatar person={editor} /></Link>}
        {timestamp && <span className="byline-published">{permalink ? <Link className="practice-permalink" to={permalink} aria-label={permalinkLabel || `Open ${typeLabel || 'Practice'}`}>{timestamp}</Link> : timestamp}</span>}
      </span>
      {trailing}
      {actions && <span className="practice-header-actions">{actions}</span>}
    </div>
  </header>
}

export function PracticeBody({ body, paper }: { body: Record<string, unknown> | null; paper?: number }) {
  if (!body) return <p className="practice-deleted">This contribution was deleted.</p>
  return <RichDocument body={body} paper={paper} />
}

function paperVariant(seed: string): number {
  let hash = 0
  for (const character of seed) hash = (31 * hash + character.codePointAt(0)!) >>> 0
  return hash % 12
}

export function PracticeCard({ item: original, onDeleted, showReplies = true, onOpenReplies, repliesOpen = false, initialEditing = false, onEditingChange, commentCountOverride, footerActions }: { item: PracticeItem; onDeleted?: (id: string) => void; showReplies?: boolean; onOpenReplies?: (id: string) => void; repliesOpen?: boolean; initialEditing?: boolean; onEditingChange?: (editing: boolean) => void; commentCountOverride?: number; footerActions?: ReactNode }) {
  const { session } = usePublicSession()
  const dataSource = useAppDataSource()
  const [item, setItem] = useState(original)
  const [error, setError] = useState('')
  const owner = session?.signedIn && (session.profileId === original.author.id || session.ownedProfileIds?.includes(original.author.id))
  const commentCount = commentCountOverride ?? item.reply_count ?? 0
  const editableOwner = Boolean(owner && !item.deleted && dataSource.mode !== 'preview')
  const [editing, setEditing] = useState(false)
  useEffect(() => setItem(original), [original])
  useEffect(() => {
    setEditing(initialEditing && editableOwner)
  }, [initialEditing, editableOwner])
  async function remove() {
    if (!window.confirm('Delete this Practice? Its public text and images will be removed.')) return
    const response = await dataSource.request(`/api/practices/${item.id}`, { method: 'DELETE', credentials: 'same-origin' })
    if (!response.ok) { setError('Could not delete this Practice.'); return }
    notifyProfileActivity()
    onDeleted?.(item.id)
    setItem({ ...item, body: null, deleted: true })
  }
  const ownerActions = owner && !item.deleted ? <>
    {editableOwner && <button type="button" onClick={() => {
      const next = !editing
      setEditing(next)
      onEditingChange?.(next)
    }}>{editing ? 'Cancel edit' : 'Edit'}</button>}
    {dataSource.mode === 'preview'
      ? <button type="button" disabled title="Deletion is unavailable in preview">Delete</button>
      : <button type="button" onClick={() => void remove()}>Delete</button>}
  </> : null
  return <article className={`practice-card${item.kind === 'question' ? ' question-card' : ''}`}>
    <Attribution author={item.author} editor={item.editor} publishedAt={item.published_at} permalink={`/practices/${item.id}`} actions={ownerActions} trailing={!editing && !item.deleted ? <AgentIcons agents={item.agents} /> : null} status={item.kind === 'question' && !item.deleted && item.accepted_answer ? <Link className="accepted-answer-indicator" aria-label="Jump to accepted answer" title="Jump to accepted answer" to={item.accepted_answer.kind === 'comment' ? `/practices/${encodeURIComponent(item.id)}?comment=${encodeURIComponent(item.accepted_answer.id)}` : `/practices/${encodeURIComponent(item.accepted_answer.id)}`}><CircleCheck size={15} aria-hidden="true" /></Link> : null} contentType={item.kind || 'practice'} />
    {!!item.bundle_links?.length && <p className="practice-parent-preview">Used in {item.bundle_links.map((bundle, index) =>
      <span key={bundle.id}>{index > 0 && ', '}<Link to={bundle.permalink}>{bundle.title}</Link></span>)}</p>}
    <div className="practice-card-content">
    {item.deleted ? <p className="practice-deleted">Practice deleted</p> : editing && editableOwner && item.body ? <PracticeEditor initialAgents={item.agents} initialBody={item.body} editUrl={`/api/practices/${item.id}`} onPublished={updated => { if ('body' in updated) setItem(updated as PracticeItem); setEditing(false); onEditingChange?.(false) }} /> : <PracticeBody body={item.body} paper={paperVariant(`${item.id}:${item.updated_at || item.published_at}`)} />}
    {(item.parent_preview || item.parent_permalink) && <aside className="practice-parent-preview"><span className="practice-parent-label">Reply to</span><Link className="practice-parent-title" to={(item.parent_preview?.permalink || item.parent_permalink || '').replace('/#', '')}>{item.parent_preview?.title || 'Original Practice'}</Link>{item.parent_preview?.body && <div className="practice-parent-excerpt">{documentSummary(item.parent_preview.body)}</div>}</aside>}
    {item.subject && <aside className="practice-parent-preview practice-subject-preview"><span className="practice-parent-label">Reply to</span>{dataSource.mode === 'preview'
      ? <Link className="practice-parent-title" to={`/artifacts/${encodeURIComponent(item.subject.id)}`}>{item.subject.category && <span className={`artifact-kind-badge artifact-kind-${item.subject.category}`}>{item.subject.category === 'skill' ? 'Skill' : 'Bundle'}</span>} {item.subject.title}{item.subject.removed ? ' (removed)' : ''}</Link>
      : <a className="practice-parent-title" href={item.subject.permalink}>{item.subject.category && <span className={`artifact-kind-badge artifact-kind-${item.subject.category}`}>{item.subject.category === 'skill' ? 'Skill' : 'Bundle'}</span>} {item.subject.title}{item.subject.removed ? ' (removed)' : ''}</a>}</aside>}
    <footer className="practice-actions">
      <div className="practice-actions-primary">
        {!item.deleted && <ReactionActions target="practices" id={item.id} likeCount={item.like_count ?? 0} liked={item.liked_by_me ?? false} useCount={item.use_count} used={item.used_by_me} hideSignInPrompt replyHref={`/?parent=${encodeURIComponent(item.id)}`} />}
        {!item.deleted && !session?.signedIn && <a className="reaction-signin-link" href="/auth/google/start">Sign in to react</a>}
      </div>
      {!item.deleted && footerActions}
      {showReplies && (onOpenReplies
        ? <button type="button" className="practice-replies-link" aria-expanded={repliesOpen} onClick={() => onOpenReplies(item.id)}>{commentCount ? `Comment · ${commentCount}` : 'Comment'}</button>
        : <Link className="practice-replies-link" to={`/practices/${encodeURIComponent(item.id)}?comments=1`}>{commentCount ? `Comment · ${commentCount}` : 'Comment'}</Link>)}
      {!item.deleted && <ShareLink href={`/practices/${encodeURIComponent(item.id)}`} label="Share" />}
    </footer>
    {error && <p role="alert" className="composer-error">{error}</p>}
    </div>
  </article>
}

export interface ArtifactCardItem {
  agents?: string[]
  id: string
  profileId: string
  category: 'skill' | 'bundle'
  title: string
  description?: string
  readerDescription?: string
  instructions?: string
  sourceUrl?: string
  githubOwner?: string
  githubRepo?: string
  githubFolder?: string
  permalink?: string
  shortPath?: string | null
  published_at?: string
  createdAt?: string
  author: ContributorIdentity
  editor?: ContributorIdentity | null
  like_count?: number
  liked_by_me?: boolean
  use_count?: number
  used_by_me?: boolean
  comment_count?: number
  practices?: { practice_id: string; excerpt: string; permalink: string; published_at: string }[]
  gitManaged?: boolean
  includedSkills?: { id?: string; title: string; url?: string; permalink?: string; sourceUrl?: string; author?: string }[]
}

export function ArtifactCard({ artifact, onEdit, onDelete, isDetail = false }: { artifact: ArtifactCardItem; onEdit?: (item: ArtifactCardItem) => void; onDelete?: (id: string) => void; isDetail?: boolean }) {
  const { session } = usePublicSession()
  const dataSource = useAppDataSource()
  const [searchParams] = useSearchParams()
  const location = useLocation()
  const [removed, setRemoved] = useState(false)
  const [error, setError] = useState('')
  const owner = session?.signedIn && (session.profileId === artifact.profileId || session.ownedProfileIds?.includes(artifact.profileId))
  const permalink = artifact.permalink || `/artifacts/${encodeURIComponent(artifact.id)}`
  const appPath = `/artifacts/${encodeURIComponent(artifact.id)}`
  const commentsParams = new URLSearchParams()
  if (location.pathname === appPath && searchParams.get('edit') === '1') commentsParams.set('edit', '1')
  commentsParams.set('comments', '1')
  async function remove() {
    if (!window.confirm(`Delete this ${artifact.category}? Its public content will be removed.`)) return
    if (onDelete) {
      onDelete(artifact.id)
      return
    }
    try {
      const response = await dataSource.request(`/api/artifacts/${encodeURIComponent(artifact.id)}`, { method: 'DELETE', credentials: 'same-origin' })
      if (!response.ok) throw new Error('Could not delete this artifact.')
      notifyProfileActivity()
      setRemoved(true)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not delete this artifact.')
    }
  }
  if (removed) return null
  const ownerActions = owner ? <>{!artifact.gitManaged && dataSource.mode !== 'preview' && (onEdit ? <Button size="xs" variant="ghost" type="button" onClick={() => onEdit(artifact)}>Edit</Button> : <Button asChild size="xs" variant="ghost"><Link to={`${appPath}?edit=1`}>Edit</Link></Button>)}
    {dataSource.mode === 'preview'
      ? <Button size="xs" variant="ghost" type="button" disabled title="Deletion is unavailable in preview">Delete</Button>
      : !artifact.gitManaged && <Button size="xs" variant="ghost" type="button" onClick={() => void remove()}>Delete</Button>}</> : null
  let body: Record<string, unknown> | null = null
  try { body = artifact.instructions ? JSON.parse(artifact.instructions) as Record<string, unknown> : null }
  catch { body = null }
  const replyHref = `/?about=${encodeURIComponent(artifact.id)}`
  return <article className="practice-card artifact-card">
    <Attribution author={artifact.author} editor={artifact.editor} publishedAt={artifact.published_at || artifact.createdAt} actions={ownerActions} contentType={artifact.category} />
    <div className="practice-card-content">
      <div className="post-paper artifact-post-paper" data-paper={paperVariant(`${artifact.id}:${artifact.title}:${artifact.readerDescription || ''}`)}>
        <h2 className="artifact-card-title">{dataSource.mode === 'preview' ? <Link to={appPath}>{artifact.title}</Link> : <a href={permalink}>{artifact.title}</a>}</h2>
        {artifact.readerDescription && <p className="artifact-reader-description">{artifact.readerDescription}</p>}
      </div>
      <AgentIcons agents={artifact.agents} />
      <ArtifactMetadata key={`${artifact.id}:${artifact.sourceUrl || ''}:${artifact.description || ''}:${Boolean(artifact.readerDescription)}:${artifact.instructions || ''}`} category={artifact.category} permalink={permalink} shortPath={artifact.shortPath} sourceUrl={artifact.sourceUrl} owner={Boolean(owner)} isDetail={isDetail} hasReaderDescription={Boolean(artifact.readerDescription)} localInstructions={body && <PracticeBody body={body} />} agentDescription={artifact.description} />
      {artifact.gitManaged && artifact.sourceUrl && <p className="git-managed-note">Managed from <a href={artifact.sourceUrl} target="_blank" rel="noreferrer">GitHub</a></p>}
      {isDetail && artifact.gitManaged && <ArtifactHumanArticle artifactId={artifact.id} />}
      {artifact.category === 'bundle' && (artifact.includedSkills?.length || 0) > 0 && <section className="artifact-included-skills"><h3>Included Skills</h3><ul>{artifact.includedSkills?.map((skill, index) => <li key={skill.id || skill.permalink || skill.url || `${skill.title}-${index}`}>{skill.permalink || skill.url || skill.sourceUrl ? <a href={skill.permalink || skill.url || skill.sourceUrl}>{skill.title}</a> : skill.title}{skill.author ? ` · ${skill.author}` : ''}</li>)}</ul></section>}
      {artifact.category === 'bundle' && (artifact.practices?.length || 0) > 0 && <section className="artifact-practices-in-bundle"><h3>Practices in this setup</h3><ul>{artifact.practices?.map(practice => <li key={practice.practice_id}><Link to={practice.permalink.replace('/#', '')}>{practice.excerpt}</Link></li>)}</ul></section>}
      <footer className="practice-actions">
        <div className="practice-actions-primary">
          <ReactionActions target="artifacts" id={artifact.id} likeCount={artifact.like_count ?? 0} liked={artifact.liked_by_me ?? false} useCount={artifact.use_count} used={artifact.used_by_me} hideSignInPrompt replyHref={replyHref} />
          {!session?.signedIn && <a className="reaction-signin-link" href="/auth/google/start">Sign in to react</a>}
        </div>
        <Link className="practice-replies-link" to={`${appPath}?${commentsParams}`}>{artifact.comment_count ? `Comment · ${artifact.comment_count}` : 'Comment'}</Link>
        <ShareLink href={appPath} label="Share" />
      </footer>
      {error && <p role="alert" className="composer-error">{error}</p>}
    </div>
  </article>
}

function ArtifactHumanArticle({ artifactId }: { artifactId: string }) {
  const dataSource = useAppDataSource()
  const [html, setHtml] = useState('')
  useEffect(() => {
    let active = true
    dataSource.request(`/artifacts/${encodeURIComponent(artifactId)}?view=reader`, { cache: 'no-store', headers: { Accept: 'text/html' } })
      .then(response => response.ok ? response.text() : '')
      .then(value => { if (active) setHtml(value) })
      .catch(() => { if (active) setHtml('') })
    return () => { active = false }
  }, [artifactId, dataSource])
  return html ? <section className="artifact-human-article" aria-label="About this publication" dangerouslySetInnerHTML={{ __html: html }} /> : null
}

export function ReactionActions({ target, id, likeCount, liked, useCount, used, hideSignInPrompt = false, replyHref }: { target: 'practices' | 'replies' | 'artifacts'; id: string; likeCount: number; liked: boolean; useCount?: number; used?: boolean; hideSignInPrompt?: boolean; replyHref?: string }) {
  const { session } = usePublicSession()
  const dataSource = useAppDataSource()
  const unavailable = dataSource.mode === 'preview'
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [likeState, setLikeState] = useState({ count: likeCount, active: liked })
  const [useReactionState, setUseReactionState] = useState({ count: useCount ?? 0, active: used ?? false })
  async function toggle(reaction: 'like' | 'use') {
    if (!session?.signedIn || busy) return
    setBusy(true); setError('')
    const oldLike = likeState
    const oldUse = useReactionState
    try {
      const active = reaction === 'like' ? likeState.active : useReactionState.active
      const response = await dataSource.request(`/api/${target}/${encodeURIComponent(id)}/${reaction}`, { method: active ? 'DELETE' : 'POST', credentials: 'same-origin', headers: { Accept: 'application/json' } })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.error || 'Could not update reaction.')
      if (reaction === 'like') setLikeState({ count: payload.count, active: payload.active })
      else {
        setUseReactionState({ count: payload.count, active: payload.active })
        notifyProfileActivity()
      }
    } catch (cause) {
      setLikeState(oldLike); setUseReactionState(oldUse)
      setError(cause instanceof Error ? cause.message : 'Could not update reaction.')
    } finally { setBusy(false) }
  }
  return <span className="reaction-actions">
    <Button size="sm" variant="ghost" type="button" className="heart-action" aria-label={`Like · ${likeState.count}`} title={unavailable ? 'Reactions are unavailable in preview' : 'Like'} aria-pressed={likeState.active} disabled={!session?.signedIn || busy || unavailable} onClick={() => void toggle('like')}><span aria-hidden="true">♥</span><span>Like</span><span aria-hidden="true">{likeState.count}</span></Button>
    {target !== 'replies' && <span className="reaction-use-reply-group"><Button size="sm" variant="ghost" type="button" className="use-action" aria-label={`Use it · ${useReactionState.count}`} title={unavailable ? 'Reactions are unavailable in preview' : 'Use it'} aria-pressed={useReactionState.active} disabled={!session?.signedIn || busy || unavailable} onClick={() => void toggle('use')}><span aria-hidden="true">＋</span><span>Use it</span><span aria-hidden="true">{useReactionState.count}</span></Button>{replyHref && <Link className="practice-write-about" to={replyHref}><ArrowRight size={16} aria-hidden="true" /> Reply</Link>}</span>}
    {!session?.signedIn && !hideSignInPrompt && <a href="/auth/google/start">Sign in to react</a>}
    {error && <span role="alert" className="reaction-error">{error}</span>}
  </span>
}
