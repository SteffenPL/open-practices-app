import { createContext, useContext, useSyncExternalStore, type ReactNode } from 'react'
import { feedPreviewData, allPreviewPractices, createPreviewPractice, createPreviewReply, initialPreviewReplies, previewArtifacts, previewProfiles, type FeedPreviewScenario } from '../pages/feed-preview-fixtures'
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
  const publishedIds: string[] = []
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
      return artifact ? jsonResponse({ item: { id: artifact.id, title: artifact.title, permalink: artifact.permalink, removed: false } satisfies ArtifactSubject }) : jsonResponse({ error: 'Artifact not found' }, 404)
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
