import { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, X } from 'lucide-react'
import type { LinkGalleryItem } from './link-gallery-data'

import { cachedPreviewMetadata, getPreviewMetadata, type Metadata } from './previewMetadata'
import { useAppDataSource } from '../data/app-data-source'

function LinkCard({ item, onRemove }: { item: LinkGalleryItem; onRemove?: (url: string) => void }) {
  const dataSource = useAppDataSource()
  const card = useRef<HTMLElement>(null)
  const parsed = new URL(item.url)
  const directImage = /\.(?:avif|bmp|gif|ico|jpe?g|png|svg|webp)$/i.test(parsed.pathname)
  const [metadata, setMetadata] = useState<Metadata>(() => cachedPreviewMetadata(item.url) ?? {})
  const [imageFailed, setImageFailed] = useState(false)

  useEffect(() => {
    if (directImage || parsed.protocol !== 'https:' || !card.current) return
    let active = true
    let timer: number
    function load() {
      timer = window.setTimeout(() => {
        void getPreviewMetadata(item.url, dataSource.request).then(data => { if (active) setMetadata(data) })
      }, 350)
    }
    const observer = typeof IntersectionObserver === 'undefined' ? null : new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        observer?.disconnect()
        load()
      }
    })
    if (observer) observer.observe(card.current)
    else load()
    return () => { active = false; clearTimeout(timer); observer?.disconnect() }
  }, [item.url, directImage, parsed.protocol, dataSource])

  const image = directImage ? item.url : metadata.image
  return <article ref={card} className="link-gallery-card">
    <a href={item.url} target="_blank" rel="noopener noreferrer">
      {image && !imageFailed && <img className="link-gallery-image" src={image} alt=""
        loading="lazy" referrerPolicy="no-referrer" onError={() => setImageFailed(true)} />}
      <strong>{item.title || metadata.title || parsed.hostname.replace(/^www\./, '')}</strong>
      <span>{item.url.replace(/^https?:\/\//i, '')}</span>
    </a>
    {onRemove && <button type="button" aria-label={`Remove ${item.url} from link gallery`} onClick={() => onRemove(item.url)}><X aria-hidden="true" size={16} /></button>}
  </article>
}

const visibleCount = 3

export function LinkGallery({ items, onRemove }: { items: LinkGalleryItem[]; onRemove?: (url: string) => void }) {
  const [firstUrl, setFirstUrl] = useState('')
  const carousel = items.length > visibleCount
  const first = Math.max(0, items.findIndex(item => item.url === firstUrl))
  const visible = carousel
    ? Array.from({ length: visibleCount }, (_, n) => items[(first + n) % items.length])
    : items

  function advance(direction: number) {
    setFirstUrl(items[(first + direction + items.length) % items.length].url)
  }

  if (!items.length) return null
  return <div className={carousel ? 'link-gallery is-carousel' : 'link-gallery'}>
    {carousel && <div className="link-gallery-nav">
      <button type="button" aria-label="Previous link previews" onClick={() => advance(-1)}><ChevronLeft size={17} /></button>
      <span aria-live="polite" aria-atomic="true">{first + 1} / {items.length}</span>
      <button type="button" aria-label="Next link previews" onClick={() => advance(1)}><ChevronRight size={17} /></button>
    </div>}
    <div className="link-gallery-cards">{visible.map(item => <LinkCard key={item.url} item={item} onRemove={onRemove} />)}</div>
  </div>
}
