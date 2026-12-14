import { Button } from '../components/ui/button'
import { urlLabelRange } from './compactLinks'
import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { safeLink, safeImage } from './nodes'
import { LinkGallery } from './LinkGallery'
import { collectLinkGalleryItems, standaloneUrl } from './link-gallery-data'
import { ARTIFACT_CITATION_TITLE, artifactCitationId, fetchArtifactCitationLabels, isGeneratedArtifactLabel } from './artifactCitationLabels'
import { useAppDataSource } from '../data/app-data-source'

function ReadMore({ children }: { children: ReactNode }) {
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
  return <div className="read-more-shell"><div className={`read-more-content${expanded ? ' is-expanded' : ' is-clamped'}`} ref={ref} style={!expanded && clampHeight !== null ? { maxHeight: `${clampHeight}px`, overflow: 'hidden' } : undefined}>{children}</div>{overflow && <Button variant="link" aria-expanded={expanded} className="read-more-toggle" type="button" onClick={() => setExpanded(value => !value)}>{expanded ? 'Read less' : 'Read more'}</Button>}</div>
}

function safeHref(value: string): string | null {
  if (/^\/artifacts\/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$/.test(value)) return value
  if (/^\/#\/profile\/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$/.test(value)) return value
  return safeLink(value)
}

// Only shorten labels that spell out their own destination. Keep authored formatting.
function linkLabel(node: Record<string, unknown>, href: string, key: string, fallback: ReactNode) {
  if (!Array.isArray(node.children) || !node.children.every(child => child?.type === 'text' && typeof child.text === 'string')) return fallback
  const text = node.children.map(child => child.text).join('')
  const range = urlLabelRange(text, href)
  if (!range) return fallback
  let position = 0
  return node.children.map((child, i) => {
    const start = position
    position += child.text.length
    const label = text.slice(Math.max(start, range.start), Math.min(position, range.end))
    return label ? renderNode({ ...child, text: label }, `${key}-label-${i}`) : null
  })
}

function renderNode(value: unknown, key: string, artifactLabels: Map<string, string> = new Map()): ReactNode {
  if (!value || typeof value !== 'object') return null
  const node = value as Record<string, unknown>
  const children = Array.isArray(node.children) ? node.children.map((child, index) => renderNode(child, `${key}-${index}`, artifactLabels)) : []
  switch (node.type) {
    case 'root': return <div className="practice-body-content" key={key}>{children}</div>
    case 'paragraph': {
      const href = standaloneUrl(node)
      return <p key={key}>{href ? <a href={href} target="_blank" rel="noopener noreferrer">{linkLabel(node, href, key, children)}</a> : children.length ? children : <br />}</p>
    }
    case 'heading': return node.tag === 'h1' ? <h1 key={key}>{children}</h1> : node.tag === 'h2' ? <h2 key={key}>{children}</h2> : <h3 key={key}>{children}</h3>
    case 'quote': return <blockquote key={key}>{children}</blockquote>
    case 'list': return node.listType === 'number' ? <ol key={key} start={typeof node.start === 'number' ? node.start : 1}>{children}</ol> : <ul key={key}>{children}</ul>
    case 'listitem': return <li key={key}>{children}</li>
    case 'code': return <pre key={key}><code className={typeof node.language === 'string' && node.language ? `language-${node.language}` : undefined}>{children}</code></pre>
    case 'horizontalrule': return <hr key={key} />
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
    case 'link':
    case 'autolink': {
      const href = typeof node.url === 'string' ? safeHref(node.url) : null
      const internal = href?.startsWith('/#/')
      const citationId = artifactCitationId(href)
      const authoredLabel = typeof node.children === 'object' && Array.isArray(node.children) ? node.children.map(child => child?.type === 'text' && typeof child.text === 'string' ? child.text : '').join('') : ''
      const currentLabel = citationId && node.title === ARTIFACT_CITATION_TITLE && isGeneratedArtifactLabel(authoredLabel) ? artifactLabels.get(citationId) : undefined
      return href ? <a key={key} href={href} target={internal ? undefined : '_blank'} rel={internal ? undefined : 'noopener noreferrer'}>{currentLabel || linkLabel(node, href, key, children)}</a> : <span key={key}>{children}</span>
    }
    case 'url-preview': {
      const href = typeof node.url === 'string' ? safeLink(node.url) : null
      if (!href) return null
      const label = typeof node.title === 'string' && node.title ? node.title : href
      const shown = safeLink(label) === href ? label.replace(/^https?:\/\//i, '').replace(/^([^/?#]+)\/$/, '$1') : label
      return <a key={key} className="inline-url-preview" href={href} target="_blank" rel="noopener noreferrer">{shown}</a>
    }
    case 'image': return isSafeImageSource(node.src) ? <img key={key} className="rich-image" src={node.src} alt={typeof node.altText === 'string' ? node.altText : ''} loading="lazy" /> : null
    case 'url-gallery': return null
    case 'tab': return '\t'
    case 'linebreak': return <br key={key} />
    default: return null
  }
}

export function RichDocument({ body, paper }: { body: Record<string, unknown>; paper?: number }) {
  const dataSource = useAppDataSource()
  const root = body?.root
  const [artifactLabels, setArtifactLabels] = useState<Map<string, string>>(new Map())
  useEffect(() => {
    const ids: string[] = []
    const visit = (value: unknown) => {
      if (!value || typeof value !== 'object') return
      const node = value as Record<string, unknown>
      if (node.type === 'link' || node.type === 'autolink') {
        const id = artifactCitationId(node.url)
        const label = Array.isArray(node.children) ? node.children.map(child => child && typeof child === 'object' && (child as Record<string, unknown>).type === 'text' ? String((child as Record<string, unknown>).text ?? '') : '').join('') : ''
        if (id && node.title === ARTIFACT_CITATION_TITLE && isGeneratedArtifactLabel(label)) ids.push(id)
      }
      if (Array.isArray(node.children)) node.children.forEach(visit)
    }
    visit(root)
    let active = true
    fetchArtifactCitationLabels(ids, dataSource.request).then(labels => { if (active) setArtifactLabels(labels) }).catch(() => { if (active) setArtifactLabels(new Map()) })
    return () => { active = false }
  }, [root, dataSource])
  if (!root || typeof root !== 'object' || ((root as Record<string, unknown>).type !== 'root' && !Array.isArray((root as Record<string, unknown>).children))) return <p className="practice-body-fallback">This content is unavailable.</p>
  const gallery = collectLinkGalleryItems(body)
  return <div className="practice-body">{paper === undefined
    ? <ReadMore>{renderNode(root, 'root', artifactLabels)}</ReadMore>
    : <div className="post-paper" data-paper={paper}><ReadMore>{renderNode(root, 'root', artifactLabels)}</ReadMore></div>}
    {gallery.length > 0 && <LinkGallery items={gallery} />}</div>
}

function isSafeImageSource(value: unknown): value is string { return typeof value === 'string' && safeImage(value) }
