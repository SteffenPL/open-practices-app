import { useSearchParams } from 'react-router-dom'
import { ArtifactAuthoring } from './ArtifactAuthoring'
import { usePublicSession } from '../auth/usePublicSession'
import { useEffect, useState } from 'react'
import { ArtifactCard, type ArtifactCardItem } from './PracticeEditor'
import { useAppDataSource } from '../data/app-data-source'
import { useProfileRevision } from './useProfileRevision'
import './profile.css'

export function ArtifactDirectoryPage({ category }: { category: 'skill' | 'bundle' }) {
  const dataSource = useAppDataSource()
  const revision = useProfileRevision()
  const { session } = usePublicSession()
  const [params, setParams] = useSearchParams()
  const creating = session?.signedIn && dataSource.mode !== 'preview' && params.get('new') === '1' && params.get('type') === category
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
  return <>
    {creating && session?.signedIn && session.profileId && <ArtifactAuthoring category={category} profileId={session.profileId} initiallyOpen onSaved={() => setParams(previous => { const next = new URLSearchParams(previous); next.delete('new'); return next }, { replace: true })} />}
    {loading ? <p role="status">Loading {heading.toLowerCase()}…</p> : error ? <p role="alert" className="timeline-error">{error}</p> : items.length
      ? <section className="profile-artifacts-list" aria-label={heading}>{items.map(item => <ArtifactCard key={item.id} artifact={item} />)}</section>
      : <p className="timeline-empty">No {heading.toLowerCase()} published yet.</p>}
  </>
}
