import { useState } from 'react'

export function UrlPreviewDecorator({ update, url, title, collapsed }: { update: (url: string, title: string, collapsed: boolean) => void; url: string; title: string; collapsed: boolean }) {
  const [urlValue, setUrlValue] = useState(url)
  const [titleValue, setTitleValue] = useState(title)
  const parsed = new URL(url)
  const displayTitle = title || parsed.hostname.replace(/^www\./, '')
  return collapsed
    ? <div className="url-preview-editor"><a href={url} target="_blank" rel="noopener noreferrer">{title || url}</a><button type="button" onClick={() => update(url, title, false)}>Show preview</button></div>
    : <aside className="link-preview link-preview-editor"><a href={url} target="_blank" rel="noopener noreferrer"><strong>{displayTitle}</strong><span>{parsed.pathname === '/' ? url : `${parsed.hostname}${parsed.pathname}`}</span></a><label>Title<input aria-label="Preview title" value={titleValue || displayTitle} onChange={event => setTitleValue(event.target.value)} onBlur={() => update(url, titleValue, collapsed)} /></label><label>URL<input aria-label="Preview URL" value={urlValue} onChange={event => setUrlValue(event.target.value)} onBlur={() => update(urlValue, titleValue, collapsed)} /></label><button type="button" onClick={() => update(urlValue, titleValue, true)}>Show as link</button></aside>
}
