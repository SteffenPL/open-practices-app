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
  async function load() {
    try {
      const response = await fetch('/api/practices', { headers: { Accept: 'application/json' } })
      if (!response.ok) throw new Error('Could not load Practices.')
      const payload = await response.json()
      setItems(Array.isArray(payload.items) ? payload.items as PracticeItem[] : [])
      setError('')
    } catch {
      setError('Practices could not be loaded. Try again in a moment.')
    } finally { setLoading(false) }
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
      </section>
    </div>
  </main>
}
