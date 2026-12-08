import { useProfileRevision } from './useProfileRevision'
import { useEffect, useState } from 'react'
import { ArtifactCard, PracticeCard, type ArtifactCardItem, type PracticeItem } from './PracticeEditor'
import { useAppDataSource } from '../data/app-data-source'

export function UsedPractices({ profileId }: { profileId: string }) {
  const dataSource = useAppDataSource()
  const revision = useProfileRevision()
  const [items, setItems] = useState<(PracticeItem | (ArtifactCardItem & { used_at?: string }))[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    dataSource.request(`/api/profile/${encodeURIComponent(profileId)}/used`, { cache: 'no-store', headers: { Accept: 'application/json' } })
      .then(async response => {
        const payload = await response.json()
        if (!response.ok) throw new Error(payload.error || 'Could not load Used Practices.')
        if (active) setItems(Array.isArray(payload.items) ? payload.items as (PracticeItem | (ArtifactCardItem & { used_at?: string }))[] : [])
      })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load Used Practices.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [dataSource, profileId, revision])
  return <section className="used-practices" aria-label="Used Practices"><h2>Used Practices</h2>
    {loading ? <p role="status">Loading Used Practices…</p> : error ? <p role="alert">{error}</p> : items.length ? items.map(item => <div key={item.id}><p className="used-practices-date">Using since {item.used_at ? new Date(item.used_at).toLocaleDateString() : 'recently'}</p>{'category' in item ? <ArtifactCard artifact={item} /> : <PracticeCard item={item} />}</div>) : <p>No Practices marked as used yet.</p>}
  </section>
}
