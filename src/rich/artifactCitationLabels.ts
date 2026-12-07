export type ArtifactCitationLabel = { id: string; label: string }
export const ARTIFACT_CITATION_TITLE = 'open-practices:artifact-citation'

const ARTIFACT_PERMALINK = /^\/?artifacts\/([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12})$/
const GENERATED_LABEL = /^@[A-Za-z0-9_-]+\/(?:skills|bundles)\/[a-z0-9-]+$/i

export function artifactCitationId(href: unknown): string | null {
  if (typeof href !== 'string') return null
  const match = ARTIFACT_PERMALINK.exec(href)
  return match?.[1] ?? null
}

export function isGeneratedArtifactLabel(label: string): boolean {
  return GENERATED_LABEL.test(label)
}

/** Keep the stored citation label when an editor refreshes it for display. */
export function preserveAuthoredCitationLabels(body: Record<string, unknown>, authored: Record<string, unknown>): Record<string, unknown> {
  const labels = new Map<string, string[]>()
  const collect = (value: unknown) => {
    if (!value || typeof value !== 'object') return
    const node = value as Record<string, unknown>
    if (node.type === 'link' && node.title === ARTIFACT_CITATION_TITLE) {
      const id = artifactCitationId(node.url)
      const children = Array.isArray(node.children) ? node.children : []
      const label = children.map(child => child && typeof child === 'object' && (child as Record<string, unknown>).type === 'text' ? String((child as Record<string, unknown>).text ?? '') : '').join('')
      if (id && isGeneratedArtifactLabel(label)) labels.set(id, [...(labels.get(id) ?? []), label])
    }
    if (Array.isArray(node.children)) node.children.forEach(collect)
  }
  const restored = JSON.parse(JSON.stringify(body)) as Record<string, unknown>
  const replacements = new Map<string, number>()
  collect(authored.root)
  const restore = (value: unknown) => {
    if (!value || typeof value !== 'object') return
    const node = value as Record<string, unknown>
    if (node.type === 'link' && node.title === ARTIFACT_CITATION_TITLE) {
      const id = artifactCitationId(node.url)
      const children = Array.isArray(node.children) ? node.children : []
      const label = children.map(child => child && typeof child === 'object' && (child as Record<string, unknown>).type === 'text' ? String((child as Record<string, unknown>).text ?? '') : '').join('')
      const originals = id ? labels.get(id) : undefined
      if (id && originals?.length && isGeneratedArtifactLabel(label) && Array.isArray(node.children) && node.children.length === 1) {
        const index = replacements.get(id) ?? 0
        if (index < originals.length) {
          const text = node.children[0] as Record<string, unknown>
          if (text?.type === 'text') text.text = originals[index]
          replacements.set(id, index + 1)
        }
      }
    }
    if (Array.isArray(node.children)) node.children.forEach(restore)
  }
  restore(restored.root)
  return restored
}

export async function fetchArtifactCitationLabels(ids: string[]): Promise<Map<string, string>> {
  const unique = [...new Set(ids)].slice(0, 100)
  if (!unique.length) return new Map()
  const response = await fetch(`/api/artifact-citations?ids=${encodeURIComponent(unique.join(','))}`, { headers: { Accept: 'application/json' } })
  if (!response.ok) return new Map()
  const payload = await response.json()
  return new Map((Array.isArray(payload.items) ? payload.items : []).filter((item: unknown): item is ArtifactCitationLabel =>
    Boolean(item && typeof item === 'object' && typeof (item as ArtifactCitationLabel).id === 'string' && typeof (item as ArtifactCitationLabel).label === 'string'))
    .map((item: ArtifactCitationLabel) => [item.id, item.label]))
}
