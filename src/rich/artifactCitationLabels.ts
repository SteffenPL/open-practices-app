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
