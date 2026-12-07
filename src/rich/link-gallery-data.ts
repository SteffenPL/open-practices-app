import { safeLink } from './nodes'

export type LinkGalleryItem = { url: string; title?: string }

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

// Old snapshots sometimes stored a standalone URL as plain paragraph text.
export function standaloneUrl(node: Record<string, unknown>) {
  if (node.type !== 'paragraph' || !Array.isArray(node.children) || node.children.length !== 1) return null
  const child = node.children[0]
  if (!record(child) || child.type !== 'text' || typeof child.text !== 'string' || !/^https?:\/\/\S+$/i.test(child.text)) return null
  return safeLink(child.text)
}

export function collectLinkGalleryItems(body: unknown): LinkGalleryItem[] {
  const items = new Map<string, LinkGalleryItem>()
  const hidden = new Set<string>()
  function visit(node: unknown) {
    if (!record(node) || node.type === 'code') return
    if (node.type === 'url-gallery') {
      for (const value of Array.isArray(node.removedUrls) ? node.removedUrls : []) {
        const url = typeof value === 'string' && safeLink(value)
        if (url) hidden.add(url)
      }
      return
    }
    const linked = node.type === 'link' || node.type === 'autolink' || node.type === 'url-preview'
    const url = linked && typeof node.url === 'string' ? safeLink(node.url) : standaloneUrl(node)
    if (url) {
      if (node.type === 'url-preview' && node.collapsed === true) hidden.add(url)
      const title = typeof node.title === 'string' && node.title ? node.title : items.get(url)?.title
      items.set(url, { url, title })
    }
    if (!linked && Array.isArray(node.children)) node.children.forEach(visit)
  }
  if (record(body)) visit(body.root)
  return [...items.values()].filter(item => !hidden.has(item.url))
}
