export function documentSummary(body: Record<string, unknown> | null) {
  const pieces: string[] = []
  function visit(node: unknown) {
    if (!node || typeof node !== 'object') return
    const value = node as { text?: unknown; children?: unknown[] }
    if (typeof value.text === 'string') pieces.push(value.text)
    if (Array.isArray(value.children)) value.children.forEach(visit)
  }
  visit(body?.root)
  return pieces.join(' ').replace(/\s+/g, ' ').trim()
}
