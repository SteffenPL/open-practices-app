import { useSearchParams } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { Button } from '../components/ui/button'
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
  const { session, loading: sessionLoading } = usePublicSession()
  const [params, setParams] = useSearchParams()
  const creating = session?.signedIn && dataSource.mode !== 'preview' && params.get('new') === '1'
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
    <header className="feed-heading"><h1>{heading}</h1>
      {!sessionLoading && !creating && (session?.signedIn && session.profileId
        ? <Button type="button" disabled={dataSource.mode === 'preview'} onClick={() => setParams({ new: '1' })}><Plus aria-hidden="true" />New {category === 'skill' ? 'Skill' : 'Bundle'}</Button>
        : <Button asChild><a href={`/auth/google/start?create=${category}`} title="Sign in to publish"><Plus aria-hidden="true" />New {category === 'skill' ? 'Skill' : 'Bundle'}</a></Button>)}
    </header>
    {creating && session?.signedIn && session.profileId && <ArtifactAuthoring category={category} profileId={session.profileId} initiallyOpen onSaved={() => setParams({}, { replace: true })} />}
    {loading ? <p role="status">Loading {heading.toLowerCase()}…</p> : error ? <p role="alert" className="timeline-error">{error}</p> : items.length
      ? <div className="profile-artifacts-list">{items.map(item => <ArtifactCard key={item.id} artifact={item} />)}</div>
      : <p className="timeline-empty">No {heading.toLowerCase()} published yet.</p>}
  </div></main>
}
