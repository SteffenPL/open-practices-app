import { useState } from 'react'
import { PublicSessionContext } from '../auth/public-session-context'
import { PracticeEditor, PracticeCard, type PracticeItem, type ReplyItem } from './PracticeEditor'
import './theme-preview.css'

const author = { id: 'theme-author', display_name: 'Ada Chen' }
const replyAuthor = { id: 'theme-replier', display_name: 'Jules Park' }
const now = '2026-12-07T10:24:00.000Z'
const body = (text: string) => ({ root: { type: 'root', version: 1, direction: null, format: '', indent: 0, children: [{ type: 'paragraph', version: 1, direction: null, format: '', indent: 0, children: [{ type: 'text', version: 1, text, detail: 0, format: 0, mode: 'normal', style: '' }] }] } })
const original: PracticeItem = { id: 'theme-parent', body: body('Use a short checklist to keep review focused on correctness and clarity.'), published_at: now, permalink: '/practices/theme-parent', author, reply_count: 2 }
const child: PracticeItem = { id: 'theme-child', body: body('Keep review feedback close to the change. When a pull request has separate concerns, I leave one comment per concern and suggest the smallest safe edit.'), published_at: now, permalink: '/practices/theme-child', parent_practice_id: original.id, parent_permalink: original.permalink, parent_preview: { title: 'Reviewing a small pull request', permalink: original.permalink, body: original.body, kind: 'Skill' }, author: replyAuthor, reply_count: 1 }
const another: PracticeItem = { id: 'theme-other', body: body('I keep a scratch file of the commands I actually use. Updating it after a task is more reliable than rebuilding a perfect setup guide later.'), published_at: now, permalink: '/practices/theme-other', author, reply_count: 1 }

export function ThemePreviewPage() {
  const [items, setItems] = useState([child, another])
  const [replies, setReplies] = useState<ReplyItem[]>([{ id: 'theme-reply-1', practice_id: original.id, body: body('I include the test command in the summary so the author can rerun it quickly.'), published_at: now, permalink: '#', reply_to_id: null, author: replyAuthor, like_count: 1 }])
  const [replyTo, setReplyTo] = useState<string | undefined>()
  const addReply = (newBody: Record<string, unknown>) => setReplies(current => [...current, { id: `preview-${Date.now()}`, practice_id: original.id, body: newBody, published_at: new Date().toISOString(), permalink: '#', reply_to_id: replyTo ?? null, author, like_count: 0 }])
  const replyText = (reply: ReplyItem) => {
    const root = reply.body?.root as { children?: Array<{ children?: Array<{ text?: string }> }> } | undefined
    return root?.children?.[0]?.children?.[0]?.text || 'Example reply'
  }
  return <PublicSessionContext.Provider value={{ session: { signedIn: true, loginAvailable: false, displayName: 'Ada Chen', profileId: author.id }, loading: false, refresh: async () => {} }}>
    <main className="timeline-page theme-preview-page"><div className="timeline-shell practice-detail-shell">
      <header className="feed-heading"><h1>Theme workshop</h1><span>Development preview · example data</span></header>
      <div className="practice-detail-layout"><section className="practice-detail-content" aria-label="Feed examples">
        <h2 className="theme-preview-section-title">Feed</h2>
        <PracticeEditor onPublished={() => {}} onLocalPublish={newBody => setItems(current => [{ id: `preview-${Date.now()}`, body: newBody, published_at: new Date().toISOString(), permalink: '#', author, reply_count: 0 }, ...current])} />
        {items.map(item => <PracticeCard key={item.id} item={item} showReplies={false} />)}
      </section><aside className="discussion-panel theme-preview-discussion"><section className="discussion"><h2>Replies</h2>{replies.map(reply => <article className="discussion-reply" key={reply.id}><header className="practice-byline"><span className="practice-avatar">J</span><a>{reply.author.display_name}</a><time>Today</time></header><div className="practice-body">{replyText(reply)}</div><footer><button type="button" onClick={() => setReplyTo(reply.id)}>Reply to this</button><button type="button">♡ {reply.like_count}</button></footer></article>)}<PracticeEditor key={replyTo || 'root'} discussionId={original.id} replyToId={replyTo} onPublished={() => {}} onLocalPublish={addReply} /></section></aside></div>
    </div></main>
  </PublicSessionContext.Provider>
}
