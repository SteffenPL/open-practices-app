import { createContext, useContext, useSyncExternalStore, type ReactNode } from 'react'
import { feedPreviewData, allPreviewPractices, createPreviewPractice, createPreviewReply, initialPreviewReplies, previewArtifacts, previewProfiles, previewWriter, type FeedPreviewScenario } from '../pages/feed-preview-fixtures'
import type { PracticeItem, ReplyItem } from '../pages/PracticeEditor'
import type { ArtifactSubject } from '../pages/PracticeEditor'

export interface AppDataSource {
  readonly mode: 'api' | 'preview'
  request(input: RequestInfo | URL, init?: RequestInit): Promise<Response>
  getScenario(): FeedPreviewScenario
  setScenario(scenario: FeedPreviewScenario): void
  subscribe(listener: () => void): () => void
}

export const apiDataSource: AppDataSource = {
  mode: 'api',
  request: (input, init) => fetch(input, init),
  getScenario: () => 'typical',
  setScenario: () => {},
  subscribe: () => () => {},
}

const DataSourceContext = createContext<AppDataSource>(apiDataSource)
export function AppDataSourceProvider({ source, children }: { source: AppDataSource; children: ReactNode }) {
  return <DataSourceContext.Provider value={source}>{children}</DataSourceContext.Provider>
}
export function useAppDataSource() { return useContext(DataSourceContext) }
export function useFeedPreviewScenario(source: AppDataSource) {
  return useSyncExternalStore(source.subscribe, source.getScenario, source.getScenario)
}

function jsonResponse(value: unknown, status = 200): Response {
  return new Response(JSON.stringify(value), { status, headers: { 'Content-Type': 'application/json' } })
}
function parsedBody(init?: RequestInit): Record<string, unknown> {
  if (typeof init?.body !== 'string') return {}
  try { return JSON.parse(init.body) as Record<string, unknown> } catch { return {} }
}

export function createPreviewDataSource(): AppDataSource {
  let scenario: FeedPreviewScenario = 'typical'
  const listeners = new Set<() => void>()
  const allItems = allPreviewPractices()
  const items = new Map<string, PracticeItem>(allItems.map(item => [item.id, item]))
  const replies = new Map<string, ReplyItem[]>(Object.entries(initialPreviewReplies()))
  const artifactComments = new Map<string, ReplyItem[]>(previewArtifacts.map(artifact => [artifact.id, []]))
  const publishedIds: string[] = []
  const profileId = previewWriter.id
  const profileRecords = new Map(previewProfiles.map(person => [person.id, { id: person.id, displayName: person.display_name, githubHandle: person.id === 'preview-responder' ? 'julespark' : null, pictureUrl: null as string | null }]))
  const profileRecord = (id: string) => profileRecords.get(id) ?? null
  const ownProfile = () => profileRecord(profileId)!
  const linkedProfiles = () => [
    { ...ownProfile(), primary: true },
    { ...profileRecord('preview-responder')!, primary: false },
  ]
  const scenarioItems = () => {
    const ids = [...publishedIds, ...feedPreviewData(scenario).items.map(item => item.id)]
    return [...new Set(ids)].flatMap(id => { const item = items.get(id); return item ? [item] : [] })
  }
  const scenarioListeners = () => listeners.forEach(listener => listener())
  function getPractice(id: string) {
    const item = items.get(id)
    if (!item) return null
    return { item, replies: replies.get(id) ?? [], child_practices: [...items.values()].filter(child => child.parent_practice_id === id) }
  }
  function responseFor(url: URL, init?: RequestInit): Response {
    const method = (init?.method ?? 'GET').toUpperCase()
    const path = url.pathname
    if (method === 'GET' && path === '/api/practices') {
      const about = url.searchParams.get('about')
      const feed = scenarioItems().filter(item => !about || item.subject?.id === about)
      return jsonResponse({ items: feed, has_more: false, ...(about ? { about } : {}) })
    }
    if (path === '/api/profile/github-claim' && method === 'GET') return jsonResponse({ verifiedLogin: null })
    if (path === '/api/profile/groups' && method === 'GET') return jsonResponse({ members: linkedProfiles() })
    const profileMatch = path.match(/^\/api\/profile\/([^/]+)(?:\/(activity|practices|used|artifacts))?$/)
    if (profileMatch && method === 'GET') {
      const requestedId = decodeURIComponent(profileMatch[1])
      const identity = profileRecord(requestedId)
      if (!identity) return jsonResponse({ error: 'Profile not found' }, 404)
      const section = profileMatch[2]
      if (!section) return jsonResponse(identity)
      const authored = [...items.values()].filter(item => item.author.id === requestedId)
      if (section === 'practices') return jsonResponse({ items: authored })
      if (section === 'used') return jsonResponse({ items: requestedId === 'preview-responder' ? [{ ...items.get('preview-parent')!, used_at: '2026-12-05T10:24:00.000Z' }] : [] })
      if (section === 'artifacts') return jsonResponse({ items: (requestedId === 'preview-responder' ? previewArtifacts : []).map(artifact => ({ id: artifact.id, profileId: requestedId, category: artifact.category, name: artifact.title, title: artifact.title, permalink: artifact.permalink, sourceUrl: `https://github.com/adachen/${artifact.category === 'skill' ? 'skills' : 'bundles'}`, githubOwner: 'adachen', githubRepo: artifact.category === 'skill' ? 'skills' : 'bundles', githubFolder: artifact.category, description: artifact.category === 'skill' ? 'Use for focused pull request reviews.' : 'A compact review setup.', author: { id: requestedId, display_name: identity.displayName }, comment_count: artifactComments.get(artifact.id)?.filter(comment => !comment.deleted).length ?? 0 })), examples: { skill: [], bundle: [] } })
      const entries: { type: string; at: string; item: unknown }[] = authored.map(item => ({ type: 'practice', at: item.published_at, item }))
      if (requestedId === 'preview-responder') entries.push({ type: 'listing', at: '2026-12-06T10:24:00.000Z', item: { id: previewArtifacts[0].id, category: 'skill', name: 'Reviewing a small pull request', title: 'Reviewing a small pull request', permalink: previewArtifacts[0].permalink, githubOwner: 'adachen', githubRepo: 'skills', githubFolder: 'review-small-pull-request', sourceUrl: 'https://github.com/adachen/skills/tree/main/review-small-pull-request' } })
      return jsonResponse({ items: entries.sort((a, b) => b.at.localeCompare(a.at)) })
    }
    if (path === '/api/profile' && method === 'GET') return jsonResponse(ownProfile())
    if (path === '/api/profile' && method === 'PATCH') {
      const body = parsedBody(init)
      Object.assign(ownProfile(), { displayName: body.displayName ?? ownProfile().displayName, pictureUrl: body.pictureUrl ?? ownProfile().pictureUrl, githubHandle: body.githubHandle ?? ownProfile().githubHandle })
      return jsonResponse(ownProfile())
    }
    if (path === '/api/artifact-address' && method === 'GET') return jsonResponse({ path: '/artifacts/preview' })
    const practiceMatch = path.match(/^\/api\/practices\/([^/]+)$/)
    if (practiceMatch && method === 'GET') {
      const payload = getPractice(decodeURIComponent(practiceMatch[1]))
      return payload ? jsonResponse(payload) : jsonResponse({ error: 'Practice not found' }, 404)
    }
    const replyMatch = path.match(/^\/api\/practices\/([^/]+)\/replies$/)
    if (replyMatch && method === 'POST') {
      const practiceId = decodeURIComponent(replyMatch[1])
      if (!items.has(practiceId)) return jsonResponse({ error: 'Practice not found' }, 404)
      const body = parsedBody(init)
      const reply = createPreviewReply(practiceId, body.body as Record<string, unknown>, body.reply_to_id as string | undefined)
      replies.set(practiceId, [...(replies.get(practiceId) ?? []), reply])
      const parent = items.get(practiceId)!
      items.set(practiceId, { ...parent, reply_count: replies.get(practiceId)!.length })
      return jsonResponse({ item: reply })
    }
    if (path === '/api/practices' && method === 'POST') {
      const body = parsedBody(init)
      const item = createPreviewPractice(body.body as Record<string, unknown>, {
        parentPracticeId: body.parent_practice_id as string | undefined,
        subjectArtifactId: body.subject_artifact_id as string | undefined,
      }, [...items.values()])
      items.set(item.id, item)
      publishedIds.unshift(item.id)
      replies.set(item.id, [])
      return jsonResponse({ item })
    }
    const artifactMatch = path.match(/^\/api\/artifacts\/([^/]+)$/)
    if (artifactMatch && method === 'GET') {
      const artifact = previewArtifacts.find(item => item.id === decodeURIComponent(artifactMatch[1]))
      if (!artifact) return jsonResponse({ error: 'Artifact not found' }, 404)
      if (url.searchParams.get('detail') === '1') {
        const comments = artifactComments.get(artifact.id) ?? []
        return jsonResponse({ item: { ...artifact, profileId: 'preview-responder', author: { id: 'preview-responder', display_name: 'Jules Park' }, createdAt: '2026-12-05T10:24:00.000Z', like_count: 0, liked_by_me: false, use_count: 0, used_by_me: false, comment_count: comments.filter(comment => !comment.deleted).length }, replies: comments })
      }
      return jsonResponse({ item: { id: artifact.id, title: artifact.title, permalink: artifact.permalink, removed: false, category: artifact.category } satisfies ArtifactSubject })
    }
    const artifactCommentsMatch = path.match(/^\/api\/artifacts\/([^/]+)\/comments(?:\/([^/]+))?$/)
    if (artifactCommentsMatch) {
      const [, rawArtifactId, rawCommentId] = artifactCommentsMatch
      const artifactId = decodeURIComponent(rawArtifactId)
      if (!previewArtifacts.some(artifact => artifact.id === artifactId)) return jsonResponse({ error: 'Artifact not found' }, 404)
      const comments = artifactComments.get(artifactId) ?? []
      if (method === 'POST' && !rawCommentId) {
        const body = parsedBody(init)
        const replyToId = typeof body.reply_to_id === 'string' ? body.reply_to_id : undefined
        if (replyToId && !comments.some(comment => comment.id === replyToId && !comment.deleted)) return jsonResponse({ error: 'Comment target not found.' }, 404)
        const comment = createPreviewReply(artifactId, body.body as Record<string, unknown>, replyToId)
        const artifactComment = { ...comment, practice_id: null, artifact_id: artifactId, permalink: `/#/artifacts/${artifactId}?reply=${encodeURIComponent(comment.id)}` }
        artifactComments.set(artifactId, [...comments, artifactComment])
        return jsonResponse({ item: artifactComment })
      }
      if (rawCommentId) {
        const commentId = decodeURIComponent(rawCommentId)
        const index = comments.findIndex(comment => comment.id === commentId)
        if (index < 0) return jsonResponse({ error: 'Comment not found.' }, 404)
        if (method === 'PATCH') {
          const body = parsedBody(init)
          const updated = { ...comments[index], body: body.body as Record<string, unknown>, updated_at: new Date().toISOString() }
          artifactComments.set(artifactId, comments.map(comment => comment.id === commentId ? updated : comment))
          return jsonResponse({ item: updated })
        }
        if (method === 'DELETE') {
          const deleted = { ...comments[index], body: null, deleted: true }
          artifactComments.set(artifactId, comments.map(comment => comment.id === commentId ? deleted : comment))
          return jsonResponse({ deleted: true })
        }
      }
    }
    if (path === '/api/profiles/search' && method === 'GET') {
      const query = (url.searchParams.get('q') ?? '').toLowerCase()
      return jsonResponse({ items: previewProfiles.filter(person => person.display_name.toLowerCase().includes(query)) })
    }
    if (path === '/api/artifact-citations' && method === 'GET') {
      const query = (url.searchParams.get('search') ?? '').toLowerCase()
      const ids = (url.searchParams.get('ids') ?? '').split(',').filter(Boolean)
      const found = previewArtifacts.filter(item => ids.length ? ids.includes(item.id) : item.title.toLowerCase().includes(query) || item.label.toLowerCase().includes(query) || item.permalink.toLowerCase().includes(query))
      if (url.searchParams.has('url')) {
        const item = previewArtifacts.find(entry => url.searchParams.get('url')?.includes(entry.permalink))
        return jsonResponse({ item: item ?? null })
      }
      return jsonResponse({ items: found.map(item => ({ ...item, sourceUrl: null })) })
    }
    if (path === '/api/preview' && method === 'GET') {
      const value = url.searchParams.get('url') ?? ''
      const parsed = new URL(value)
      const title = value.includes('github.com/adachen/review-small-pull-request') ? 'Reviewing a small pull request' : parsed.hostname
      return jsonResponse({ title, description: 'Example link preview', image: null })
    }
    return jsonResponse({ error: 'This action is unavailable in preview data.' }, 501)
  }
  return {
    mode: 'preview',
    request(input, init) { return Promise.resolve(responseFor(new URL(typeof input === 'string' ? input : input instanceof URL ? input.href : input.url, 'http://preview.local'), init)) },
    getScenario: () => scenario,
    setScenario(next) { scenario = next; scenarioListeners() },
    subscribe(listener) { listeners.add(listener); return () => listeners.delete(listener) },
  }
}
