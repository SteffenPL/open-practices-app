import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ArtifactCard, type ArtifactCardItem, type ReplyItem } from './PracticeEditor'
import { PracticeDiscussion } from './PracticePage'
import { useAppDataSource } from '../data/app-data-source'
import { usePublicSession } from '../auth/usePublicSession'
import { notifyProfileActivity } from './useProfileRevision'
import { ArtifactAuthoring } from './ArtifactAuthoring'

export function ArtifactPage() {
  const { id = '' } = useParams()
  const dataSource = useAppDataSource()
  const { session } = usePublicSession()
  const [searchParams, setSearchParams] = useSearchParams()
  const [artifact, setArtifact] = useState<ArtifactCardItem | null>(null)
  const [comments, setComments] = useState<ReplyItem[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [deleted, setDeleted] = useState(false)
  const editMode = searchParams.get('edit') === '1'

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    setDeleted(false)
    setArtifact(null)
    setComments([])
    dataSource.request(`/api/artifacts/${encodeURIComponent(id)}?detail=1`, { headers: { Accept: 'application/json' } })
      .then(async response => {
        const payload = await response.json()
        if (!response.ok) throw new Error(payload.error || 'Artifact not found.')
        if (active) { setArtifact(payload.item as ArtifactCardItem); setComments(payload.replies ?? []) }
      })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Artifact not found.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [dataSource, id])
  function finishEditing() {
    setSearchParams(previous => { const next = new URLSearchParams(previous); next.delete('edit'); return next })
    void dataSource.request(`/api/artifacts/${encodeURIComponent(id)}?detail=1`, { headers: { Accept: 'application/json' } })
      .then(async response => {
        if (!response.ok) throw new Error('Could not reload this artifact.')
        const payload = await response.json()
        if (!payload.item) throw new Error('Could not reload this artifact.')
        setArtifact(payload.item as ArtifactCardItem)
      })
      .catch(cause => setError(cause instanceof Error ? cause.message : 'Could not reload this artifact.'))
    notifyProfileActivity()
  }
  useEffect(() => {
    const count = comments.filter(comment => !comment.deleted).length
    setArtifact(current => current ? { ...current, comment_count: count } : current)
  }, [comments])
  const isOwner = Boolean(session?.signedIn && artifact && (session.profileId === artifact.profileId || session.ownedProfileIds?.includes(artifact.profileId)))
  return <main className="timeline-page"><div className="timeline-shell artifact-detail-page">
    <header className="feed-heading"><h1>{artifact?.category === 'skill' ? 'Skill' : artifact?.category === 'bundle' ? 'Bundle' : 'Artifact'}</h1><Link to={`/profile/${encodeURIComponent(artifact?.profileId || '')}`}>Back to profile</Link></header>
    {loading && <p role="status">Loading artifact…</p>}
    {error && <p role="alert" className="timeline-error">{error}</p>}
    {deleted && <p role="status">This artifact was deleted.</p>}
    {!loading && !error && artifact && <>
      <ArtifactCard artifact={artifact} isDetail onDelete={artifactId => { void dataSource.request(`/api/artifacts/${encodeURIComponent(artifactId)}`, { method: 'DELETE', credentials: 'same-origin' }).then(response => { if (response.ok) { setArtifact(null); setDeleted(true) } else setError('Could not delete this artifact.') }) }} />
      {editMode && isOwner && !artifact.gitManaged && dataSource.mode !== 'preview' && <ArtifactAuthoring profileId={artifact.profileId} artifact={artifact} onSaved={finishEditing} />}
      <PracticeDiscussion artifact id={id} replies={comments} focusOnMount={searchParams.get('comments') === '1'} onRepliesChange={setComments} />
    </>}
  </div></main>
}

export function ArtifactPageRoute() {
  const { id = '' } = useParams()
  return <ArtifactPage key={id} />
}
