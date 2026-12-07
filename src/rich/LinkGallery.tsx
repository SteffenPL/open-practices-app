import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import type { LinkGalleryItem } from './link-gallery-data'

export function LinkGallery({ items, onRemove }: { items: LinkGalleryItem[]; onRemove?: (url: string) => void }) {
  const [titles, setTitles] = useState<Record<string, string>>({})
  const requested = useRef(new Set<string>())
  useEffect(() => {
    const pending = items.filter(item => !item.title && new URL(item.url).hostname === 'github.com' && !requested.current.has(item.url))
    if (!pending.length) return
    const timer = window.setTimeout(() => pending.forEach(item => {
      requested.current.add(item.url)
      fetch(`/api/preview?url=${encodeURIComponent(item.url)}`, { credentials: 'omit', referrerPolicy: 'no-referrer' })
        .then(async response => response.ok ? await response.json() as { title?: unknown } : null)
        .then(data => { if (data && typeof data.title === 'string') setTitles(current => ({ ...current, [item.url]: data.title as string })) })
        .catch(() => {})
    }), 250)
    return () => window.clearTimeout(timer)
  }, [items])

  if (!items.length) return null
  return <div className="link-gallery-cards">{items.map(item => {
    const { url } = item
    const parsed = new URL(url)
    const title = item.title || titles[url]
    return <article className="link-gallery-card" key={url}>
      <a href={url} target="_blank" rel="noopener noreferrer">
        <strong>{title || parsed.hostname.replace(/^www\./, '')}</strong>
        <span>{url.replace(/^https?:\/\//i, '')}</span>
      </a>
      {onRemove && <button type="button" aria-label={`Remove ${url} from link gallery`} onClick={() => onRemove(url)}><X aria-hidden="true" size={16} /></button>}
    </article>
  })}</div>
}
