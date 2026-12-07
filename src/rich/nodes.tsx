import { type ReactNode } from 'react'
import { AutoLinkNode, LinkNode } from '@lexical/link'
import { HeadingNode } from '@lexical/rich-text'
import { DecoratorNode, $applyNodeReplacement, type EditorConfig, type NodeKey, type SerializedLexicalNode } from 'lexical'

export type SerializedImageNode = SerializedLexicalNode & { src: string; altText: string; title?: string }
export type SerializedUrlPreviewNode = SerializedLexicalNode & { url: string; title: string; collapsed: boolean }
export type SerializedUrlGalleryNode = SerializedLexicalNode & { removedUrls: string[] }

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
  decorate() {
    const url = safeLink(this.__url)
    return url ? <a className="rich-inline-link" href={url} target="_blank" rel="noopener noreferrer">{this.__title || url}</a> : null
  }
}
export function $createUrlPreviewNode(url: string, title = '', collapsed = false) { return $applyNodeReplacement(new UrlPreviewNode(url, title, collapsed)) }

/** Stores dismissed gallery cards in the document without changing their inline links. */
export class UrlGalleryNode extends DecoratorNode<null> {
  __removedUrls: string[]
  static getType() { return 'url-gallery' }
  isInline() { return false }
  static clone(node: UrlGalleryNode) { return new UrlGalleryNode(node.__removedUrls, node.__key) }
  static importJSON(serialized: SerializedUrlGalleryNode) { return $createUrlGalleryNode(serialized.removedUrls) }
  constructor(removedUrls: string[] = [], key?: NodeKey) { super(key); this.__removedUrls = [...new Set(removedUrls.map(value => safeLink(value)).filter((value): value is string => Boolean(value)))] }
  exportJSON(): SerializedUrlGalleryNode { return { type: 'url-gallery', version: 1, removedUrls: this.__removedUrls } }
  createDOM() { const element = document.createElement('span'); element.hidden = true; return element }
  updateDOM() { return false }
  decorate() { return null }
  getRemovedUrls() { return this.getLatest().__removedUrls }
  setRemovedUrls(urls: string[]) { this.getWritable().__removedUrls = [...new Set(urls)] }
}
export function $createUrlGalleryNode(removedUrls: string[] = []) { return $applyNodeReplacement(new UrlGalleryNode(removedUrls)) }
export const richNodes = [HeadingNode, LinkNode, AutoLinkNode, ImageNode, UrlPreviewNode, UrlGalleryNode]
export const richTheme = {
  code: 'rich-code-block',
  text: { underline: 'rich-underline', strikethrough: 'rich-strike', underlineStrikethrough: 'rich-underline-strike', code: 'rich-inline-code' },
  paragraph: 'practice-editor-paragraph', heading: { h1: 'rich-heading', h2: 'rich-heading', h3: 'rich-heading' }, link: 'rich-inline-link' }

export const safeLink = (value: string) => {
  if (value.length > 4096) return null
  try { const url = new URL(value); return ['https:', 'http:'].includes(url.protocol) && Boolean(url.hostname) && !url.username && !url.password ? url.href : null } catch { return null }
}
export const safeImage = (value: string) => /^https?:\/\//i.test(value) || /^data:image\/(?:png|jpeg|gif|webp);base64,/i.test(value)
