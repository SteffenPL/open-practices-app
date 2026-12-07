import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { PracticeCard, type PracticeItem } from './PracticeEditor'

export function PracticePage() {
  const { id = '' } = useParams()
  const [item, setItem] = useState<PracticeItem | null>(null)
  const [state, setState] = useState<'loading' | 'missing' | 'ready' | 'error'>('loading')
  useEffect(() => {
    let active = true
    fetch(`/api/practices/${encodeURIComponent(id)}`, { headers: { Accept: 'application/json' } })
      .then(async response => {
        if (response.status === 404) { if (active) setState('missing'); return }
        if (!response.ok) throw new Error('Request failed')
        const payload = await response.json()
        if (active) { setItem(payload.item as PracticeItem); setState('ready') }
      })
      .catch(() => { if (active) setState('error') })
    return () => { active = false }
  }, [id])
  return <main className="timeline-page"><div className="timeline-shell">
    <header className="feed-heading"><h1>Practice</h1><Link to="/">Back to feed</Link></header>
    {state === 'loading' && <p role="status" className="timeline-empty">Loading Practice…</p>}
    {state === 'error' && <p role="alert" className="timeline-error">This Practice could not be loaded.</p>}
    {state === 'missing' && <p className="timeline-empty">Practice not found.</p>}
    {state === 'ready' && item && <PracticeCard item={item} />}
  </div></main>
}
