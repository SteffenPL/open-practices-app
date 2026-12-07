import { useRef, useState } from 'react'
import { LexicalComposer } from '@lexical/react/LexicalComposer'
import { RichTextPlugin } from '@lexical/react/LexicalRichTextPlugin'
import { ContentEditable } from '@lexical/react/LexicalContentEditable'
import { HistoryPlugin } from '@lexical/react/LexicalHistoryPlugin'
import { OnChangePlugin } from '@lexical/react/LexicalOnChangePlugin'
import { useLexicalComposerContext } from '@lexical/react/LexicalComposerContext'
import { $getRoot, type EditorState, type LexicalEditor } from 'lexical'
import { Link } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'
import { ReadMore, RichDocument, RichToolbarPlugin, richNodes, richTheme } from '../rich/RichContent'

const config = { namespace: 'OpenPractices', theme: richTheme, nodes: richNodes, onError(error: Error) { console.error('Could not render Practice content', error) } }

function BodyStatePlugin({ onChange, onEditor }: { onChange: (state: EditorState) => void; onEditor: (editor: LexicalEditor) => void }) {
  const [editor] = useLexicalComposerContext()
  onEditor(editor)
  return <OnChangePlugin onChange={(state) => onChange(state)} />
}

export function PracticeEditor({ onPublished, discussionId, replyToId, parentPracticeId, sourceUrl, initialBody, editUrl }: { onPublished: (item: PracticeItem | ReplyItem) => void; discussionId?: string; replyToId?: string; parentPracticeId?: string; sourceUrl?: string; initialBody?: Record<string, unknown>; editUrl?: string }) {
  const { session } = usePublicSession()
  const [state, setState] = useState<EditorState | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const editorRef = useRef<LexicalEditor | null>(null)
  const replying = Boolean(discussionId)
  const safeSource = (() => {
    try { const url = new URL(sourceUrl || ''); return url.protocol === 'https:' && url.hostname === 'github.com' ? url.href : undefined }
    catch { return undefined }
  })()
  const initialConfig = initialBody ? { ...config, editorState: JSON.stringify(initialBody) } : safeSource ? {
    ...config,
    editorState: JSON.stringify({ root: { children: [{ children: [{ children: [{ detail: 0, format: 0, mode: 'normal', style: '', text: safeSource, type: 'text', version: 1 }], direction: null, format: '', indent: 0, type: 'link', version: 1, url: safeSource, rel: null, target: null, title: null }], direction: null, format: '', indent: 0, type: 'paragraph', version: 1 }], direction: null, format: '', indent: 0, type: 'root', version: 1 } }),
  } : config
  async function publish() {
    if (!session?.signedIn || !state) return
    const body = state.toJSON()
    const text = state.read(() => $getRoot().getTextContent())
    if (!text.trim() && !JSON.stringify(body).includes('"type":"image"')) { setError('Add text or an image before publishing.'); return }
    setBusy(true); setError('')
    try {
      const response = await fetch(editUrl || (replying ? `/api/practices/${discussionId}/replies` : '/api/practices'), {
        method: editUrl ? 'PATCH' : 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(editUrl ? { body } : replying ? { body, reply_to_id: replyToId ?? null } : { body, parent_practice_id: parentPracticeId ?? null }),
      })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.error || 'Could not publish this Practice.')
      onPublished(payload.item as PracticeItem)
      setState(null)
      editorRef.current?.update(() => $getRoot().clear())
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not publish this Practice.')
    } finally { setBusy(false) }
  }
  return <section className="practice-composer" aria-label={replying ? 'Write a reply' : 'Write a Practice'}>
    <h2>{replying ? (replyToId ? 'Reply to this reply' : 'Join the discussion') : 'Share a practice'}</h2>
    {!session?.signedIn && <p className="composer-signin">Sign in to {replying ? 'reply' : 'share what works for you'}. <a href="/auth/google/start">Sign in</a></p>}
    {session?.signedIn && <>
      <LexicalComposer key={editUrl || safeSource || (initialBody ? 'initial-body' : 'blank')} initialConfig={initialConfig}>
        <div className="practice-editor-wrap">
          <RichToolbarPlugin />
          <RichTextPlugin contentEditable={<ContentEditable className="practice-editor" aria-label="Practice text" />} placeholder={<div className="practice-editor-placeholder">A sentence is enough to get started…</div>} ErrorBoundary={({ children }) => <>{children}</>} />
          <HistoryPlugin />
          <BodyStatePlugin onChange={setState} onEditor={(editor) => { editorRef.current = editor }} />
        </div>
      </LexicalComposer>
      <div className="composer-actions"><span>{replying ? 'Replies appear in this discussion.' : 'Keep it simple. Tools and links are optional.'}</span><button type="button" onClick={publish} disabled={busy}>{busy ? (editUrl ? 'Saving…' : 'Publishing…') : editUrl ? 'Save changes' : replying ? 'Publish reply' : 'Publish practice'}</button></div>
      {error && <p className="composer-error" role="alert">{error}</p>}
    </>}
  </section>
}

export interface PracticeItem {
  id: string
  body: Record<string, unknown>
  published_at: string
  updated_at?: string
  permalink: string
  parent_practice_id?: string | null
  parent_permalink?: string | null
  author: { id: string; display_name: string; picture_url?: string | null }
}

export interface ReplyItem {
  id: string
  practice_id: string
  body: Record<string, unknown>
  published_at: string
  updated_at?: string
  permalink: string
  reply_to_id: string | null
  author: PracticeItem['author']
}

export function PracticeBody({ body }: { body: Record<string, unknown> }) {
  return <ReadMore><RichDocument body={body} /></ReadMore>
}

export function PracticeCard({ item }: { item: PracticeItem }) {
  return <article className="practice-card">
    <header className="practice-byline"><span className="practice-avatar" aria-hidden="true">{item.author.display_name.slice(0, 1).toUpperCase()}</span><strong>{item.author.display_name}</strong><time dateTime={item.published_at}>{new Date(item.published_at).toLocaleString()}</time></header>
    <PracticeBody body={item.body} />
    <footer><Link to={`/practices/${item.id}`} aria-label="Open Practice">Open discussion</Link></footer>
  </article>
}
