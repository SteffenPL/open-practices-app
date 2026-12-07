import { expect, it } from 'vitest'
import { collectLinkGalleryItems } from './link-gallery-data'

it('keeps old URL paragraphs and preview titles while respecting authored destinations and dismissals', () => {
  const url = 'https://example.org/tool'
  const label = 'https://example.org/label'
  const old = 'https://example.org/old'
  const text = (value: string) => ({ type: 'text', text: value })
  const link = { type: 'link', url, children: [text(label)] }
  const root = { type: 'root', children: [
    { type: 'paragraph', children: [link] },
    { type: 'url-preview', url, title: 'Tool guide' },
    { type: 'paragraph', children: [text(old)] },
    { type: 'code', children: [{ ...link, url: label }] },
    { type: 'url-preview', url: 'https://example.org/hidden', collapsed: true },
  ] }
  expect(collectLinkGalleryItems({ root })).toEqual([{ url, title: 'Tool guide' }, { url: old }])
  expect(collectLinkGalleryItems({ root: { ...root, children: [...root.children,
    { type: 'url-gallery', removedUrls: [url, old] },
  ] } })).toEqual([])
})
