import { useEffect, useState } from 'react'
import { ArtifactCard, type ArtifactCardItem } from './PracticeEditor'
import { useAppDataSource } from '../data/app-data-source'
import { useProfileRevision } from './useProfileRevision'
import './profile.css'

export function ArtifactDirectoryPage({ category }: { category: 'skill' | 'bundle' }) {
  const dataSource = useAppDataSource()
  const revision = useProfileRevision()
  const [items, setItems] = useState<ArtifactCardItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    dataSource.request(`/api/artifacts?category=${category}`, { cache: 'no-store', headers: { Accept: 'application/json' } })
      .then(async response => {
        const payload = await response.json()
        if (!response.ok) throw new Error(payload.error || `Could not load ${category === 'skill' ? 'Skills' : 'Bundles'}.`)
        if (active) setItems(Array.isArray(payload.items) ? payload.items as ArtifactCardItem[] : [])
      })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load artifacts.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [dataSource, category, revision])

  const heading = category === 'skill' ? 'Skills' : 'Bundles'
  return <main className="timeline-page"><div className="timeline-shell artifact-directory-page">
    <header className="feed-heading"><h1>{heading}</h1></header>
    {loading ? <p role="status">Loading {heading.toLowerCase()}…</p> : error ? <p role="alert" className="timeline-error">{error}</p> : items.length
      ? <div className="profile-artifacts-list">{items.map(item => <ArtifactCard key={item.id} artifact={item} />)}</div>
      : <p className="timeline-empty">No {heading.toLowerCase()} published yet.</p>}
  </div></main>
}
