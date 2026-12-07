import './timeline.css'
import { useEffect, useState } from 'react'
import { PracticeCard, PracticeEditor, type PracticeItem } from './PracticeEditor'
import { useSearchParams } from 'react-router-dom'

export function TimelineFeed() {
  const [searchParams] = useSearchParams()
  const sourceUrl = searchParams.get('source') || undefined
  const [items, setItems] = useState<PracticeItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [hasMore, setHasMore] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  async function load(last?: PracticeItem) {
    if (last) setLoadingMore(true)
    const suffix = last ? '?' + new URLSearchParams({ before: last.published_at, before_id: last.id }) : ''
    try {
      const response = await fetch('/api/practices' + suffix, { headers: { Accept: 'application/json' } })
      if (!response.ok) throw new Error('Could not load Practices.')
      const payload = await response.json()
      const page: PracticeItem[] = Array.isArray(payload.items) ? payload.items as PracticeItem[] : []
      setItems(current => last ? [...current, ...page] : page)
      setHasMore(payload.has_more === true)
      setError('')
    } catch {
      setError('Practices could not be loaded. Try again in a moment.')
    } finally { setLoading(false); setLoadingMore(false) }
  }
  useEffect(() => { void load() }, [])
  function addPublished(item: PracticeItem) {
    setItems(current => [item, ...current])
  }
  return <main className="timeline-page">
    <div className="timeline-shell">
      <header className="feed-heading"><h1>Feed</h1></header>
      <PracticeEditor key={sourceUrl || 'blank'} onPublished={addPublished} sourceUrl={sourceUrl} />
      <section className="timeline-feed" aria-label="Practices">
        {loading && <p className="timeline-empty" role="status">Loading practices…</p>}
        {error && <p className="timeline-error" role="alert">{error}</p>}
        {!loading && !error && items.length === 0 && <p className="timeline-empty">No practices shared yet.</p>}
        {items.map(item => <PracticeCard key={item.id} item={item} onDeleted={id => setItems(current => current.filter(entry => entry.id !== id))} />)}
        {hasMore && <button type="button" disabled={loadingMore} onClick={() => void load(items[items.length - 1])}>{loadingMore ? 'Loading…' : 'Load more practices'}</button>}
      </section>
    </div>
  </main>
}
