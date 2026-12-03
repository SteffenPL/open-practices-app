import type { Practice } from './types'
import type { PracticeMention } from './mentionService'
import type { PracticeToolLink } from './elementService'
import type { Element } from './types'

export interface PublicPractice extends Practice {
  image_url?: string | null
  elements?: Element[]
  mentions?: PracticeMention[]
}

interface PracticePage {
  items: PublicPractice[]
  has_more?: boolean
}

async function getJSON<T>(path: string): Promise<T> {
  const response = await fetch(path, { headers: { Accept: 'application/json' } })
  if (!response.ok) {
    if (response.status === 404) throw new Error('Practice not found.')
    throw new Error(`Could not load public content (${response.status}).`)
  }
  return response.json() as Promise<T>
}

export async function listPublicPractices(page: number, limit: number): Promise<PracticePage> {
  const result = await getJSON<PracticePage | PublicPractice[]>(`/api/practices?page=${page}&limit=${limit}`)
  if (Array.isArray(result)) return { items: result, has_more: result.length === limit }
  return result
}

export async function getPublicPractice(id: string): Promise<PublicPractice> {
  return getJSON<PublicPractice>(`/api/practices/${encodeURIComponent(id)}`)
}

export function practiceTools(practice: PublicPractice): PracticeToolLink[] {
  const tools = new Map<string, PracticeToolLink>()
  for (const element of practice.elements ?? []) {
    for (const option of element.options ?? []) {
      if (option.tool) {
        const tool = option.tool as typeof option.tool & { slug?: string; install_command?: string | null; website_url?: string | null }
        tools.set(tool.id, { ...tool, slug: tool.slug || tool.name, install_command: tool.install_command ?? null } as PracticeToolLink)
      }
    }
  }
  for (const mention of practice.mentions ?? []) {
    tools.set(mention.tool.id, { ...mention.tool, slug: mention.tool.slug ?? mention.tool.name })
  }
  return [...tools.values()]
}

export function publicImageUrl(practice: Pick<PublicPractice, 'image_path' | 'image_url'>): string | null {
  if (practice.image_url) return practice.image_url
  if (!practice.image_path) return null
  return /^https?:\/\//i.test(practice.image_path) ? practice.image_path : null
}

export function isSignificantPublicUpdate(practice: Practice): boolean {
  return new Date(practice.last_significant_at).getTime() > new Date(practice.published_at).getTime()
}
