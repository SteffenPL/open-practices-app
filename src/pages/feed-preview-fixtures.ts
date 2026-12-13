import type { PracticeItem, ReplyItem } from './PracticeEditor'

export const previewWriter = { id: 'preview-writer', display_name: 'Preview writer' }
const author = { id: 'preview-author', display_name: 'Ada Chen' }
const responder = { id: 'preview-responder', display_name: 'Jules Park' }
const publishedAt = '2026-12-07T10:24:00.000Z'
export const previewBody = (text: string) => ({ root: { type: 'root', version: 1, direction: null, format: '', indent: 0, children: [{ type: 'paragraph', version: 1, direction: null, format: '', indent: 0, children: [{ type: 'text', version: 1, text, detail: 0, format: 0, mode: 'normal', style: '' }] }] } })

export const previewArtifacts = [
  { id: '00000000-0000-4000-8000-000000000001', title: 'Reviewing a small pull request', category: 'skill' as const, label: '@adachen/skills/review-small-pull-request', permalink: '/artifacts/00000000-0000-4000-8000-000000000001', instructions: previewBody('Check behavior, edge cases, and clarity before approving.') },
  { id: '00000000-0000-4000-8000-000000000002', title: 'Review toolkit', category: 'bundle' as const, label: '@adachen/bundles/review-toolkit', permalink: '/artifacts/00000000-0000-4000-8000-000000000002', instructions: previewBody('Combine focused review, test planning, and clear communication.') },
]
const parent: PracticeItem = {
  id: 'preview-parent', body: previewBody('Use a short checklist to keep review focused on correctness and clarity.'), published_at: publishedAt,
  permalink: '/practices/preview-parent', author, reply_count: 1,
}
const responseToPractice: PracticeItem = {
  id: 'preview-response', body: previewBody('Keep review feedback close to the change. When a pull request has separate concerns, I leave one comment per concern and suggest the smallest safe edit.'), published_at: publishedAt,
  permalink: '/practices/preview-response', parent_practice_id: parent.id, parent_permalink: parent.permalink,
  parent_preview: { title: 'Reviewing a small pull request', permalink: parent.permalink, body: parent.body, kind: 'Practice' }, author: responder, reply_count: 1,
}
const responseToSkill: PracticeItem = {
  id: 'preview-skill-response', body: previewBody('I use this review Skill when a change spans several independent concerns.'), published_at: publishedAt,
  permalink: '/practices/preview-skill-response', subject: { id: previewArtifacts[0].id, title: previewArtifacts[0].title, permalink: previewArtifacts[0].permalink, removed: false, category: 'skill' }, author: responder, reply_count: 0,
}
const second: PracticeItem = {
  id: 'preview-second', body: previewBody('I keep a scratch file of the commands I actually use. Updating it after a task is more reliable than rebuilding a perfect setup guide later.'), published_at: publishedAt,
  permalink: '/practices/preview-second', author, reply_count: 0,
}
const long: PracticeItem = {
  id: 'preview-long', body: previewBody('Long Practice preview: ' + 'A careful review starts with the user-visible behavior, checks each meaningful state, and keeps feedback close to the change. '.repeat(12)), published_at: publishedAt,
  permalink: '/practices/preview-long', author, reply_count: 1,
}
const replyFor = (practiceId: string, id: string, text: string): ReplyItem => ({ id, practice_id: practiceId, body: previewBody(text), published_at: publishedAt, permalink: `/#/practices/${practiceId}?reply=${id}`, reply_to_id: null, author: responder, like_count: 1 })
const seededReplies: Record<string, ReplyItem[]> = {
  [parent.id]: [replyFor(parent.id, 'preview-reply-parent', 'I include the test command in the summary so the author can rerun it quickly.')],
  [responseToPractice.id]: [replyFor(responseToPractice.id, 'preview-reply-response', 'A small focused comment is easier to verify.')],
  [responseToSkill.id]: [],
  [long.id]: [replyFor(long.id, 'preview-reply-long', 'A second note for the long-content state.')],
}

export type FeedPreviewScenario = 'typical' | 'long' | 'empty' | 'linked-parent'
const scenarios: Record<FeedPreviewScenario, PracticeItem[]> = {
  typical: [responseToPractice, second],
  long: [long],
  empty: [],
  'linked-parent': [responseToSkill],
}
export function feedPreviewData(scenario: FeedPreviewScenario): { items: PracticeItem[]; discussionItem: PracticeItem; replies: ReplyItem[] } {
  const items = scenarios[scenario]
  const discussionItem = items[0] ?? parent
  return { items, discussionItem, replies: seededReplies[discussionItem.id] ?? [] }
}
export function allPreviewPractices(): PracticeItem[] { return [parent, responseToPractice, responseToSkill, second, long] }
export function initialPreviewReplies(): Record<string, ReplyItem[]> { return Object.fromEntries(Object.entries(seededReplies).map(([id, entries]) => [id, [...entries]])) }
export const previewProfiles = [author, responder, previewWriter]
export function previewArtifactForUrl(value: string) { return previewArtifacts.find(item => value.includes(item.permalink)) ?? null }

let nextId = 0
function id(prefix: string) { nextId += 1; return `${prefix}-${Date.now()}-${nextId}` }
export function createPreviewReply(practiceId: string, replyBody: Record<string, unknown>, replyToId?: string): ReplyItem {
  const replyId = id('preview-reply')
  return { id: replyId, practice_id: practiceId, body: replyBody, published_at: new Date().toISOString(), permalink: `/#/practices/${practiceId}?reply=${replyId}`, reply_to_id: replyToId ?? null, author: previewWriter, like_count: 0 }
}
export function createPreviewPractice(practiceBody: Record<string, unknown>, options: { parentPracticeId?: string; subjectArtifactId?: string; kind?: 'practice' | 'question' } = {}, practices: PracticeItem[] = allPreviewPractices()): PracticeItem {
  const practiceId = id('preview-practice')
  const parentItem = options.parentPracticeId ? practices.find(item => item.id === options.parentPracticeId) : undefined
  const artifact = options.subjectArtifactId ? previewArtifacts.find(item => item.id === options.subjectArtifactId) : undefined
  return { id: practiceId, kind: options.kind ?? 'practice', body: practiceBody, published_at: new Date().toISOString(), permalink: `/practices/${practiceId}`, author: previewWriter, reply_count: 0,
    parent_practice_id: parentItem?.id ?? null, parent_permalink: parentItem?.permalink ?? null,
    subject: artifact ? { id: artifact.id, title: artifact.title, permalink: artifact.permalink, removed: false, category: artifact.category } : null }
}
