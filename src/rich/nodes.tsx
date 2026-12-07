import { type ReactNode } from 'react'
import { UrlPreviewDecorator } from './UrlPreviewDecorator'
import { LinkNode } from '@lexical/link'
import { HeadingNode } from '@lexical/rich-text'
import { DecoratorNode, type LexicalEditor, $applyNodeReplacement, type EditorConfig, type NodeKey, type SerializedLexicalNode } from 'lexical'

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
  decorate(editor: LexicalEditor) {
    const save = (url: string, title: string, collapsed: boolean) => {
      const href = safeLink(url)
      if (href) editor.update(() => this.setPreview(href, title.slice(0, 300), collapsed))
    }
    return <UrlPreviewDecorator update={save} url={this.__url} title={this.__title} collapsed={this.__collapsed} /> }
}
export function $createUrlPreviewNode(url: string, title = '', collapsed = false) { return $applyNodeReplacement(new UrlPreviewNode(url, title, collapsed)) }
export const richNodes = [HeadingNode, LinkNode, ImageNode, UrlPreviewNode]
export const richTheme = { paragraph: 'practice-editor-paragraph', heading: { h1: 'rich-heading', h2: 'rich-heading', h3: 'rich-heading' }, link: 'rich-inline-link' }

export const safeLink = (value: string) => {
  try { const url = new URL(value); return ['https:', 'http:'].includes(url.protocol) ? url.href : null } catch { return null }
}
export const safeImage = (value: string) => /^https?:\/\//i.test(value) || /^data:image\/(?:png|jpeg|gif|webp);base64,/i.test(value)
