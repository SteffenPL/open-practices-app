export type ArtifactCitationLabel = { id: string; label: string }
export const ARTIFACT_CITATION_TITLE = 'open-practices:artifact-citation'
export const PENDING_ARTIFACT_CITATION_TITLE = 'open-practices:artifact-citation-pending:'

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

/** Restore generated labels from the matching live Lexical links before saving an edit. */
export type EditorCitationSnapshot = {
  id: string | null
  title: string | null
  label: string
  authoredLabel?: string
  authoredFragments?: Array<{text:string;format:number}>
}

export function preserveAuthoredCitationLabels(body: Record<string, unknown>, links: EditorCitationSnapshot[]): Record<string, unknown> {
  const restored = JSON.parse(JSON.stringify(body)) as Record<string, unknown>
  let linkIndex = 0
  const visit = (value: unknown) => {
    if (!value || typeof value !== 'object') return
    const node = value as Record<string, unknown>
    if (node.type === 'link' || node.type === 'autolink') {
      const snapshot = links[linkIndex++]
      const id = artifactCitationId(node.url)
      const children = Array.isArray(node.children) ? node.children : []
      const textChildren = children.filter(child => child && typeof child === 'object' && (child as Record<string, unknown>).type === 'text') as Record<string, unknown>[]
      const label = textChildren.map(child => String(child.text ?? '')).join('')
      if (snapshot && id && snapshot.id === id && snapshot.title === ARTIFACT_CITATION_TITLE
          && node.title === ARTIFACT_CITATION_TITLE && isGeneratedArtifactLabel(snapshot.label)
          && snapshot.authoredLabel && isGeneratedArtifactLabel(snapshot.authoredLabel)
          && isGeneratedArtifactLabel(label) && textChildren.length
          && snapshot.authoredFragments?.length === textChildren.length) {
        snapshot.authoredFragments.forEach((fragment, index) => {
          textChildren[index].text = fragment.text
          textChildren[index].format = fragment.format
        })
      }
    }
    if (Array.isArray(node.children)) node.children.forEach(visit)
  }
  visit(restored.root)
  return restored
}

export async function fetchArtifactCitationLabels(ids: string[], request: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response> = fetch): Promise<Map<string, string>> {
  const unique = [...new Set(ids)].slice(0, 100)
  if (!unique.length) return new Map()
  const response = await request(`/api/artifact-citations?ids=${encodeURIComponent(unique.join(','))}`, { headers: { Accept: 'application/json' } })
  if (!response.ok) return new Map()
  const payload = await response.json()
  return new Map((Array.isArray(payload.items) ? payload.items : []).filter((item: unknown): item is ArtifactCitationLabel =>
    Boolean(item && typeof item === 'object' && typeof (item as ArtifactCitationLabel).id === 'string' && typeof (item as ArtifactCitationLabel).label === 'string'))
    .map((item: ArtifactCitationLabel) => [item.id, item.label]))
}
