import { useEffect, useRef, useState } from 'react'
import { useLexicalComposerContext } from '@lexical/react/LexicalComposerContext'
import { LinkPlugin } from '@lexical/react/LexicalLinkPlugin'
import { LinkNode, TOGGLE_LINK_COMMAND } from '@lexical/link'
import { HeadingNode, $createHeadingNode } from '@lexical/rich-text'
import { DecoratorNode, $getNodeByKey, $getSelection, $isRangeSelection, $getRoot, $createParagraphNode, $applyNodeReplacement, COMMAND_PRIORITY_LOW, PASTE_COMMAND, type EditorConfig, type NodeKey, type SerializedLexicalNode } from 'lexical'
import type { ReactNode } from 'react'

export type SerializedImageNode = SerializedLexicalNode & { src: string; altText: string; title?: string }
export type SerializedUrlPreviewNode = SerializedLexicalNode & { url: string; title: string; collapsed: boolean }

export class ImageNode extends DecoratorNode<ReactNode> {
  __src: string
  __altText: string
  __title: string
  static getType() { return 'image' }
  static clone(node: ImageNode) { return new ImageNode(node.__src, node.__altText, node.__title, node.__key) }
  static importJSON(serialized: SerializedImageNode) { return $createImageNode(serialized.src, serialized.altText, serialized.title) }
  constructor(src: string, altText: string, title = '', key?: NodeKey) { super(key); this.__src = src; this.__altText = altText; this.__title = title }
  exportJSON(): SerializedImageNode { return { type: 'image', version: 1, src: this.__src, altText: this.__altText, ...(this.__title ? { title: this.__title } : {}) } }
  createDOM(_config: EditorConfig) { const el = document.createElement('span'); el.className = 'rich-image-node'; return el }
  updateDOM() { return false }
  decorate() { return <img src={this.__src} alt={this.__altText} title={this.__title || undefined} loading="lazy" className="rich-image" /> }
}
export function $createImageNode(src: string, altText = '', title = '') { return $applyNodeReplacement(new ImageNode(src, altText, title)) }

export class UrlPreviewNode extends DecoratorNode<ReactNode> {
  __url: string
  __title: string
  __collapsed: boolean
  static getType() { return 'url-preview' }
  isInline() { return false }
  static clone(node: UrlPreviewNode) { return new UrlPreviewNode(node.__url, node.__title, node.__collapsed, node.__key) }
  static importJSON(serialized: SerializedUrlPreviewNode) { return $createUrlPreviewNode(serialized.url, serialized.title, serialized.collapsed) }
  constructor(url: string, title = '', collapsed = false, key?: NodeKey) { super(key); this.__url = url; this.__title = title; this.__collapsed = collapsed }
  exportJSON(): SerializedUrlPreviewNode { return { type: 'url-preview', version: 1, url: this.__url, title: this.__title, collapsed: this.__collapsed } }
  createDOM(_config: EditorConfig) { const el = document.createElement('div'); el.className = 'url-preview-node'; return el }
  updateDOM() { return false }
  setPreview(url: string, title: string, collapsed: boolean) { const self = this.getWritable(); self.__url = url; self.__title = title; self.__collapsed = collapsed }
  decorate() { return <UrlPreviewDecorator nodeKey={this.__key} url={this.__url} title={this.__title} collapsed={this.__collapsed} /> }
}
export function $createUrlPreviewNode(url: string, title = '', collapsed = false) { return $applyNodeReplacement(new UrlPreviewNode(url, title, collapsed)) }
export const richNodes = [HeadingNode, LinkNode, ImageNode, UrlPreviewNode]
export const richTheme = { paragraph: 'practice-editor-paragraph', heading: { h1: 'rich-heading', h2: 'rich-heading', h3: 'rich-heading' }, link: 'rich-inline-link' }

const safeLink = (value: string) => {
  try { const url = new URL(value); return ['https:', 'http:'].includes(url.protocol) ? url.href : null } catch { return null }
}
const safeImage = (value: string) => /^https?:\/\//i.test(value) || /^data:image\/(?:png|jpeg|gif|webp);base64,/i.test(value)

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

function UrlPreviewDecorator({ nodeKey, url, title, collapsed }: { nodeKey: NodeKey; url: string; title: string; collapsed: boolean }) {
  const [editor] = useLexicalComposerContext()
  const [urlValue, setUrlValue] = useState(url)
  const [titleValue, setTitleValue] = useState(title)
  const parsed = new URL(url)
  const displayTitle = title || parsed.hostname.replace(/^www\./, '')
  function update(nextUrl: string, nextTitle: string, nextCollapsed: boolean) {
    const safe = safeLink(nextUrl)
    if (!safe) return
    editor.update(() => { const node = $getNodeByKey(nodeKey); if (node instanceof UrlPreviewNode) node.setPreview(safe, nextTitle.slice(0, 300), nextCollapsed) })
  }
  return collapsed
    ? <div className="url-preview-editor"><a href={url} target="_blank" rel="noopener noreferrer">{title || url}</a><button type="button" onClick={() => update(url, title, false)}>Show preview</button></div>
    : <aside className="link-preview link-preview-editor"><a href={url} target="_blank" rel="noopener noreferrer"><strong>{displayTitle}</strong><span>{parsed.pathname === '/' ? url : `${parsed.hostname}${parsed.pathname}`}</span></a><label>Title<input aria-label="Preview title" value={titleValue || displayTitle} onChange={event => setTitleValue(event.target.value)} onBlur={() => update(url, titleValue, collapsed)} /></label><label>URL<input aria-label="Preview URL" value={urlValue} onChange={event => setUrlValue(event.target.value)} onBlur={() => update(urlValue, titleValue, collapsed)} /></label><button type="button" onClick={() => update(urlValue, titleValue, true)}>Show as link</button></aside>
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
  useEffect(() => { const node = ref.current; if (!node) return; const check = () => setOverflow(node.scrollHeight > node.clientHeight + 1 || expanded); check(); if (typeof ResizeObserver === 'undefined') return; const observer = new ResizeObserver(check); observer.observe(node); node.addEventListener('load', check, true); return () => { observer.disconnect(); node.removeEventListener('load', check, true) } }, [children, expanded])
  return <div className="read-more-shell"><div className={`read-more-content${expanded ? ' is-expanded' : ' is-clamped'}`} ref={ref} style={!expanded ? { maxHeight: '9.3em', overflow: 'hidden' } : undefined}>{children}</div>{overflow && <button className="read-more-toggle" type="button" onClick={() => setExpanded(value => !value)}>{expanded ? 'Read less' : 'Read more'}</button>}</div>
}

function urlFromPlainParagraph(node: Record<string, unknown>): string | null {
  const children = node.children
  if (!Array.isArray(children) || children.length !== 1 || !children[0] || typeof children[0] !== 'object') return null
  const child = children[0] as Record<string, unknown>
  const candidate = child.type === 'text' ? child.text : child.type === 'link' && Array.isArray(child.children) && child.children.length === 1 && child.children[0] && typeof child.children[0] === 'object' ? (child.children[0] as Record<string, unknown>).text : null
  if (typeof candidate !== 'string' || candidate.trim() !== candidate) return null
  const match = candidate.match(/^https?:\/\/\S+$/i)
  return match && safeLink(match[0]) ? match[0] : null
}

function PreviewCard({ url, title: givenTitle = '', collapsedInitially = false }: { url: string; title?: string; collapsedInitially?: boolean }) {
  const [collapsed, setCollapsed] = useState(collapsedInitially)
  const parsed = new URL(url)
  const title = givenTitle || parsed.hostname.replace(/^www\./, '')
  return collapsed
    ? <p className="standalone-link"><a href={url} target="_blank" rel="noopener noreferrer">{url}</a> <button type="button" onClick={() => setCollapsed(false)}>Show preview</button></p>
    : <aside className="link-preview"><a href={url} target="_blank" rel="noopener noreferrer"><strong>{title}</strong><span>{parsed.pathname === '/' ? url : `${parsed.hostname}${parsed.pathname}`}</span></a><button type="button" onClick={() => setCollapsed(true)} aria-label="Collapse link preview">Show as link</button></aside>
}

function renderNode(value: unknown, key: string): ReactNode {
  if (!value || typeof value !== 'object') return null
  const node = value as Record<string, unknown>
  const children = Array.isArray(node.children) ? node.children.map((child, index) => renderNode(child, `${key}-${index}`)) : []
  switch (node.type) {
    case 'root': return <div className="practice-body-content" key={key}>{children}</div>
    case 'paragraph': {
      const url = urlFromPlainParagraph(node)
      return url ? <PreviewCard key={key} url={url} /> : <p key={key}>{children}</p>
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
  try { return <div className="practice-body">{renderNode(root, 'root')}</div> } catch { return <p className="practice-body-fallback">This content is unavailable.</p> }
}

export function isSafeImageSource(value: unknown): value is string { return typeof value === 'string' && safeImage(value) }
