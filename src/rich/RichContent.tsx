import { useEffect, useRef, useState } from 'react'
import { useLexicalComposerContext } from '@lexical/react/LexicalComposerContext'
import { LinkPlugin } from '@lexical/react/LexicalLinkPlugin'
import { TOGGLE_LINK_COMMAND } from '@lexical/link'
import { $createHeadingNode } from '@lexical/rich-text'
import { $getSelection, $isRangeSelection, $getRoot, $createParagraphNode, COMMAND_PRIORITY_LOW, PASTE_COMMAND } from 'lexical'
import type { ReactNode } from 'react'
import { safeLink, safeImage, $createImageNode, $createUrlPreviewNode } from './nodes'

function RichToolbar() {
  const [editor] = useLexicalComposerContext()
  const fileRef = useRef<HTMLInputElement>(null)
  const [linkOpen, setLinkOpen] = useState(false)
  function heading(level: 'h1' | 'h2' | 'h3' | 'paragraph') {
    editor.update(() => { const selection = $getSelection(); if (!$isRangeSelection(selection)) return; const seen = new Set<string>(); for (const child of selection.getNodes()) { const block = child.getTopLevelElement(); if (!block || seen.has(block.getKey()) || !['paragraph', 'heading'].includes(block.getType())) continue; seen.add(block.getKey()); block.replace(level === 'paragraph' ? $createParagraphNode() : $createHeadingNode(level), true) } })
  }
  function addLink() {
    const url = safeLink(window.prompt('Link URL') || '')
    if (url) editor.dispatchCommand(TOGGLE_LINK_COMMAND, url)
  }
  async function addImage(file: File) {
    if (!/^image\/(png|jpeg|gif|webp)$/.test(file.type) || file.size > 300_000) { window.alert('Choose a PNG, JPEG, GIF or WebP image under 300 KB.'); return }
    const src = await new Promise<string>((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result)); reader.onerror = reject; reader.readAsDataURL(file) })
    if (!safeImage(src)) return
    editor.update(() => { const root = $getRoot(); const selection = $getSelection(); const node = $createImageNode(src, file.name); if ($isRangeSelection(selection)) selection.insertNodes([node]); else root.append(node) })
  }
  return <div className="rich-toolbar" role="toolbar" aria-label="Text formatting">
    <label>Format <select aria-label="Text format" defaultValue="paragraph" onChange={event => heading(event.target.value as 'paragraph' | 'h1' | 'h2' | 'h3')}><option value="paragraph">Paragraph</option><option value="h1">Heading 1</option><option value="h2">Heading 2</option><option value="h3">Heading 3</option></select></label>
    <button type="button" onMouseDown={event => event.preventDefault()} onClick={addLink}>Add link</button>
    <button type="button" onMouseDown={event => event.preventDefault()} onClick={() => { const url = safeLink(window.prompt('URL to preview') || ''); if (url) editor.update(() => { const selection = $getSelection(); const node = $createUrlPreviewNode(url); if ($isRangeSelection(selection)) selection.insertNodes([node]); else $getRoot().append(node) }) }}>Insert URL preview</button>
    <button type="button" onMouseDown={event => event.preventDefault()} onClick={() => setLinkOpen(!linkOpen)}>Add image URL</button>
    <button type="button" onMouseDown={event => event.preventDefault()} onClick={() => fileRef.current?.click()}>Upload image</button>
    <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/gif,image/webp" hidden onChange={event => { const file = event.target.files?.[0]; if (file) void addImage(file); event.currentTarget.value = '' }} />
    {linkOpen && <ImageUrlForm onAdd={src => { editor.update(() => { const selection = $getSelection(); const node = $createImageNode(src); if ($isRangeSelection(selection)) selection.insertNodes([node]); else $getRoot().append(node) }); setLinkOpen(false) }} />}
  </div>
}
function ImageUrlForm({ onAdd }: { onAdd: (src: string) => void }) {
  const [value, setValue] = useState('')
  const [error, setError] = useState('')
  return <form className="image-url-form" onSubmit={event => { event.preventDefault(); const url = safeLink(value); if (!url) { setError('Enter an http or https image URL.'); return } onAdd(url) }}><input aria-label="Image URL" value={value} onChange={event => setValue(event.target.value)} placeholder="https://example.com/image.png" /><button>Add</button>{error && <span role="alert">{error}</span>}</form>
}

export function RichToolbarPlugin() { return <><LinkPlugin /><RichToolbar /><ImagePastePlugin /></> }

function ImagePastePlugin() {
  const [editor] = useLexicalComposerContext()
  useEffect(() => editor.registerCommand(PASTE_COMMAND, event => {
    if (!(event instanceof ClipboardEvent)) return false
    const image = Array.from(event.clipboardData?.items ?? []).find(item => item.kind === 'file' && /^image\/(png|jpeg|gif|webp)$/.test(item.type))
    if (!image) {
      const pasted = event.clipboardData?.getData('text/plain').trim()
      const url = pasted && !/\s/.test(pasted) ? safeLink(pasted) : null
      const selection = $getSelection()
      if (!url || !$isRangeSelection(selection) || !selection.isCollapsed()) return false
      const block = selection.anchor.getNode().getTopLevelElement()
      if (!block || block.getType() !== 'paragraph' || block.getTextContent().trim()) return false
      event.preventDefault()
      const preview = $createUrlPreviewNode(url)
      block.replace(preview)
      const next = $createParagraphNode()
      preview.insertAfter(next)
      next.selectStart()
      return true
    }
    const file = image.getAsFile()
    if (!file || file.size > 300_000) return false
    event.preventDefault()
    const reader = new FileReader()
    reader.onload = () => {
      const src = String(reader.result)
      if (safeImage(src)) editor.update(() => { const selection = $getSelection(); const node = $createImageNode(src, file.name); if ($isRangeSelection(selection)) selection.insertNodes([node]); else $getRoot().append(node) })
    }
    reader.readAsDataURL(file)
    return true
  }, COMMAND_PRIORITY_LOW), [editor])
  return null
}

export function ReadMore({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  const [overflow, setOverflow] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [clampHeight, setClampHeight] = useState<number | null>(null)
  useEffect(() => {
    const node = ref.current
    if (!node) return
    let frame = 0
    const check = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        const rects: Array<{ top: number; bottom: number }> = []
        const addRect = (rect: DOMRect) => {
          if (rect.height > 0) rects.push({ top: rect.top, bottom: rect.bottom })
        }
        const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT)
        let textNode: Node | null
        while ((textNode = walker.nextNode())) {
          if (!textNode.textContent?.trim()) continue
          const range = document.createRange()
          if (typeof range.getClientRects !== 'function') {
            setOverflow(false)
            setClampHeight(null)
            return
          }
          range.selectNodeContents(textNode)
          Array.from(range.getClientRects()).forEach(addRect)
        }
        node.querySelectorAll('br').forEach(lineBreak => addRect(lineBreak.getBoundingClientRect()))
        node.querySelectorAll('p').forEach(paragraph => {
          if (paragraph.textContent?.trim() || paragraph.querySelector('img,br')) return
          const rect = paragraph.getBoundingClientRect()
          if (rect.height <= 0) return
          const lineHeight = Number.parseFloat(getComputedStyle(paragraph).lineHeight)
          const count = Number.isFinite(lineHeight) && lineHeight > 0 ? Math.max(1, Math.round(rect.height / lineHeight)) : 1
          for (let i = 0; i < count; i++) rects.push({ top: rect.top + (i * rect.height / count), bottom: rect.top + ((i + 1) * rect.height / count) })
        })
        const lines: Array<{ top: number; bottom: number }> = []
        for (const rect of rects.sort((a, b) => a.top - b.top)) {
          const overlapping = lines.filter(line => {
            const overlap = Math.min(rect.bottom, line.bottom) - Math.max(rect.top, line.top)
            const smallerHeight = Math.min(rect.bottom - rect.top, line.bottom - line.top)
            return overlap > 0 && overlap / smallerHeight >= 0.35
          })
          if (overlapping.length === 0) {
            lines.push({ ...rect })
            continue
          }
          const first = overlapping[0]
          first.top = Math.min(first.top, rect.top)
          first.bottom = Math.max(first.bottom, rect.bottom)
          for (const extra of overlapping.slice(1)) {
            first.top = Math.min(first.top, extra.top)
            first.bottom = Math.max(first.bottom, extra.bottom)
            lines.splice(lines.indexOf(extra), 1)
          }
        }
        const seventhLine = lines.sort((a, b) => a.top - b.top)[6]
        if (!seventhLine) {
          setOverflow(false)
          setClampHeight(null)
          return
        }
        setOverflow(true)
        setClampHeight(Math.max(0, seventhLine.top - node.getBoundingClientRect().top))
      })
    }
    check()
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(check)
    observer?.observe(node)
    node.addEventListener('load', check, true)
    document.fonts?.addEventListener?.('loadingdone', check)
    return () => {
      cancelAnimationFrame(frame)
      observer?.disconnect()
      node.removeEventListener('load', check, true)
      document.fonts?.removeEventListener?.('loadingdone', check)
    }
  }, [children])
  return <div className="read-more-shell"><div className={`read-more-content${expanded ? ' is-expanded' : ' is-clamped'}`} ref={ref} style={!expanded && clampHeight !== null ? { maxHeight: `${clampHeight}px`, overflow: 'hidden' } : undefined}>{children}</div>{overflow && <button className="read-more-toggle" type="button" onClick={() => setExpanded(value => !value)}>{expanded ? 'Read less' : 'Read more'}</button>}</div>
}

function urlFromPlainParagraph(node: Record<string, unknown>): string | null {
  const children = node.children
  if (!Array.isArray(children) || children.length !== 1 || !children[0] || typeof children[0] !== 'object') return null
  const child = children[0] as Record<string, unknown>
  const linkedUrl = child.type === 'link' && typeof child.url === 'string' ? safeLink(child.url) : null
  const candidate = child.type === 'text' ? child.text : child.type === 'link' && Array.isArray(child.children) && child.children.length === 1 && child.children[0] && typeof child.children[0] === 'object' ? (child.children[0] as Record<string, unknown>).text : null
  if (typeof candidate !== 'string' || candidate.trim() !== candidate) return null
  const match = candidate.match(/^https?:\/\/\S+$/i)
  return match && safeLink(match[0]) ? linkedUrl || match[0] : null
}

function PreviewCard({ url, title: givenTitle = '', collapsedInitially = false }: { url: string; title?: string; collapsedInitially?: boolean }) {
  const [collapsed, setCollapsed] = useState(collapsedInitially)
  const [fetchedTitle, setFetchedTitle] = useState('')
  const parsed = new URL(url)
  useEffect(() => {
    if (givenTitle || parsed.hostname !== 'github.com') return
    const controller = new AbortController()
    fetch(`/api/preview?url=${encodeURIComponent(url)}`, { credentials: 'omit', referrerPolicy: 'no-referrer', signal: controller.signal })
      .then(async response => response.ok ? await response.json() as { title?: unknown } : null)
      .then(data => { if (data && typeof data.title === 'string') setFetchedTitle(data.title) })
      .catch(() => {})
    return () => controller.abort()
  }, [givenTitle, parsed.hostname, url])
  const title = givenTitle || fetchedTitle
  const hasPreview = Boolean(title)
  if (!hasPreview || collapsed) return <p className="standalone-link"><a href={url} target="_blank" rel="noopener noreferrer">{url}</a>{hasPreview && <> <button type="button" onClick={() => setCollapsed(false)}>Show preview</button></>}</p>
  return <aside className="link-preview"><a href={url} target="_blank" rel="noopener noreferrer"><strong>{title}</strong><span>{parsed.pathname === '/' ? url : `${parsed.hostname}${parsed.pathname}`}</span></a><button type="button" onClick={() => setCollapsed(true)} aria-label="Collapse link preview">Show as link</button></aside>
}

function renderNode(value: unknown, key: string): ReactNode {
  if (!value || typeof value !== 'object') return null
  const node = value as Record<string, unknown>
  const children = Array.isArray(node.children) ? node.children.map((child, index) => renderNode(child, `${key}-${index}`)) : []
  switch (node.type) {
    case 'root': return <div className="practice-body-content" key={key}>{children}</div>
    case 'paragraph': {
      const url = urlFromPlainParagraph(node)
      return url ? <PreviewCard key={key} url={url} /> : <p key={key}>{children.length ? children : <br />}</p>
    }
    case 'heading': return node.tag === 'h1' ? <h1 key={key}>{children}</h1> : node.tag === 'h2' ? <h2 key={key}>{children}</h2> : <h3 key={key}>{children}</h3>
    case 'text': {
      let output: ReactNode = typeof node.text === 'string' ? node.text : ''
      const format = typeof node.format === 'number' ? node.format : 0
      if (format & 1) output = <strong>{output}</strong>
      if (format & 2) output = <em>{output}</em>
      if (format & 4) output = <s>{output}</s>
      if (format & 8) output = <u>{output}</u>
      if (format & 16) output = <code>{output}</code>
      return <span key={key}>{output}</span>
    }
    case 'link': {
      const href = typeof node.url === 'string' ? safeLink(node.url) : null
      return href ? <a key={key} href={href} target="_blank" rel="noopener noreferrer">{children}</a> : <span key={key}>{children}</span>
    }
    case 'url-preview': {
      const href = typeof node.url === 'string' ? safeLink(node.url) : null
      return href ? <PreviewCard key={key} url={href} title={typeof node.title === 'string' ? node.title : ''} collapsedInitially={node.collapsed === true} /> : null
    }
    case 'image': return isSafeImageSource(node.src) ? <img key={key} className="rich-image" src={node.src} alt={typeof node.altText === 'string' ? node.altText : ''} loading="lazy" /> : null
    case 'linebreak': return <br key={key} />
    default: return null
  }
}

export function RichDocument({ body }: { body: Record<string, unknown> }) {
  const root = body?.root
  if (!root || typeof root !== 'object' || ((root as Record<string, unknown>).type !== 'root' && !Array.isArray((root as Record<string, unknown>).children))) return <p className="practice-body-fallback">This content is unavailable.</p>
  return <div className="practice-body">{renderNode(root, 'root')}</div>
}

function isSafeImageSource(value: unknown): value is string { return typeof value === 'string' && safeImage(value) }
