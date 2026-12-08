import { type ContributorIdentity } from './PracticeEditor'
import { useProfileRevision } from './useProfileRevision'
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useAppDataSource } from '../data/app-data-source'
import './profile.css'
import { ArtifactAuthoring } from './ArtifactAuthoring'
import { UsedPractices } from './UsedPractices'
import { ArtifactCard, PracticeCard, PracticeEditor, type ArtifactCardItem, type PracticeItem } from './PracticeEditor'
import { usePublicSession } from '../auth/usePublicSession'

interface ProfileIdentity {
  id: string
  displayName: string | null
  githubHandle: string | null
  pictureUrl: string | null
}

type ProfileTab = 'feed' | 'practices' | 'skills' | 'bundles' | 'used'
interface ProfileActivity {
  type: 'practice' | 'listing' | 'use'
  at: string
  item: PracticeItem | {
    id: string; category: 'skill' | 'bundle'; name: string; title?: string; permalink?: string; sourceUrl?: string; profileId?: string
    githubOwner: string; githubRepo: string; githubFolder: string
    author?: ContributorIdentity
    description?: string; instructions?: string; createdAt?: string; published_at?: string
    like_count?: number; liked_by_me?: boolean; use_count?: number; used_by_me?: boolean; comment_count?: number; editor?: ContributorIdentity
  }
}

const tabs: { id: ProfileTab; label: string }[] = [
  { id: 'feed', label: 'Feed' }, { id: 'practices', label: 'Practices' },
  { id: 'skills', label: 'Skills' }, { id: 'bundles', label: 'Bundles' }, { id: 'used', label: 'Used Practices' },
]

export function ProfilePage() {
  const dataSource = useAppDataSource()
  const { profileId = '' } = useParams()
  const [profile, setProfile] = useState<ProfileIdentity | null>(null)
  const [loading, setLoading] = useState(true)
  const [tab, setTab] = useState<ProfileTab>('feed')
  useEffect(() => {
    let active = true
    setLoading(true)
    dataSource.request(`/api/profile/${encodeURIComponent(profileId)}`, { cache: 'no-store', headers: { Accept: 'application/json' } })
      .then(async response => {
        if (!response.ok) throw new Error('Profile not found')
        return await response.json() as ProfileIdentity
      })
      .then(value => { if (active) setProfile(value) })
      .catch(() => { if (active) setProfile(null) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [dataSource, profileId])

  return <main className="profile-page">
    {loading ? <p role="status">Loading profile…</p> : profile ? <>
      <section className="profile-identity" aria-label="Public profile">
        {profile.pictureUrl ? <img className="profile-picture" src={profile.pictureUrl} alt={profile.displayName || 'Profile'} /> : <span className="profile-picture profile-placeholder" aria-hidden="true">{profile.displayName?.trim().slice(0, 1).toUpperCase() || '◉'}</span>}
        <div>
          <h1>{profile.displayName?.trim() || 'Profile'}</h1>
          {profile.githubHandle && <p className="profile-github">@{profile.githubHandle.replace(/^@/, '')}</p>}
        </div>
      </section>
      <div className="profile-tabs" role="tablist" aria-label="Profile activity">
        {tabs.map(item => <button key={item.id} type="button" role="tab" id={`profile-tab-${item.id}`} aria-selected={tab === item.id} aria-controls="profile-tabpanel" onClick={() => setTab(item.id)}>{item.label}</button>)}
      </div>
      <section id="profile-tabpanel" className="profile-tabpanel" role="tabpanel" aria-labelledby={`profile-tab-${tab}`}>
        {tab === 'feed' && <ProfileFeed profileId={profile.id} />}
        {tab === 'practices' && <ProfilePractices profileId={profile.id} />}
        {tab === 'skills' && <ProfileArtifacts profileId={profile.id} category="skill" />}
        {tab === 'bundles' && <ProfileArtifacts profileId={profile.id} category="bundle" />}
        {tab === 'used' && <UsedPractices profileId={profile.id} />}
      </section>
    </> : <p role="status">Profile not found.</p>}
  </main>
}

function ProfileFeed({ profileId }: { profileId: string }) {
  const dataSource = useAppDataSource()
  const revision = useProfileRevision()
  const [items, setItems] = useState<ProfileActivity[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    setLoading(true); setError('')
    dataSource.request(`/api/profile/${encodeURIComponent(profileId)}/activity`, { cache: 'no-store', headers: { Accept: 'application/json' } })
      .then(async response => {
        const payload = await response.json()
        if (!response.ok) throw new Error(payload.error || 'Could not load profile activity.')
        if (active) setItems(Array.isArray(payload.items) ? payload.items as ProfileActivity[] : [])
      })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load profile activity.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [dataSource, profileId, revision])

  return <section className="profile-activity" aria-label="Profile feed">
    {loading ? <p role="status">Loading profile activity…</p> : error ? <p role="alert">{error}</p> : items.length ? items.map(activity => <ProfileActivityEntry key={`${activity.type}-${activity.item.id}`} activity={activity} />) : <p className="profile-empty">No activity yet.</p>}
  </section>
}

function ProfileActivityEntry({ activity }: { activity: ProfileActivity }) {
  const verb = activity.type === 'use' ? 'Started using' : 'Published'
  const timestamp = <time dateTime={activity.at}>{new Date(activity.at).toLocaleString()}</time>
  if ('category' in activity.item) {
    const item = activity.item as Extract<ProfileActivity['item'], { category: 'skill' | 'bundle' }>
    return <>
      <p className="profile-activity-label">{verb} a {item.category === 'skill' ? 'Skill' : 'Bundle'} {timestamp}</p>
      <ArtifactCard artifact={{ ...item, title: item.title || item.name, profileId: item.profileId || item.author?.id || '', author: item.author || { id: item.profileId || '', display_name: 'Open Practices contributor' }, createdAt: item.createdAt || activity.at } satisfies ArtifactCardItem} />
    </>
  }
  const item = activity.item as PracticeItem
  return <>
    <p className="profile-activity-label">{verb} a Practice {timestamp}</p>
    <PracticeCard item={item} />
  </>
}

function ProfilePractices({ profileId }: { profileId: string }) {
  const dataSource = useAppDataSource()
  const { session } = usePublicSession()
  const revision = useProfileRevision()
  const [items, setItems] = useState<PracticeItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [composing, setComposing] = useState(false)
  useEffect(() => {
    let active = true
    setLoading(true); setError('')
    dataSource.request(`/api/profile/${encodeURIComponent(profileId)}/practices`, { cache: 'no-store', headers: { Accept: 'application/json' } })
      .then(async practiceResponse => {
        const practicePayload = await practiceResponse.json()
        if (!practiceResponse.ok) throw new Error(practicePayload.error || 'Could not load Practices.')
        if (active) {
          setItems(Array.isArray(practicePayload.items) ? practicePayload.items as PracticeItem[] : [])
        }
      })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load Practices.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [dataSource, profileId, revision])
  return <section className="profile-practices" aria-label="Published Practices">
    <header className="profile-section-heading"><h2>Practices</h2>{session?.signedIn && session.profileId === profileId && (composing ? <button className="create-button" type="button" onClick={() => setComposing(false)}>Cancel</button> : <button className="create-button" type="button" onClick={() => setComposing(true)}><span aria-hidden="true">＋</span> New post</button>)}</header>
    {composing && <PracticeEditor onPublished={() => { setComposing(false); void dataSource.request(`/api/profile/${encodeURIComponent(profileId)}/practices`, { cache: 'no-store', headers: { Accept: 'application/json' } }).then(response => response.json()).then(payload => setItems(Array.isArray(payload.items) ? payload.items as PracticeItem[] : [])) }} />}
    {loading ? <p role="status">Loading Practices…</p> : error ? <p role="alert">{error}</p> : items.length ? items.map(item => <PracticeCard key={item.id} item={item} />) : <p className="profile-empty">No Practices published yet.</p>}
  </section>
}


function ProfileArtifacts({ profileId, category }: { profileId: string; category: 'skill' | 'bundle' }) {
  const dataSource = useAppDataSource()
  const { session } = usePublicSession()
  const revision = useProfileRevision()
  const [items, setItems] = useState<ArtifactCardItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    dataSource.request(`/api/profile/${encodeURIComponent(profileId)}/artifacts`, { cache: 'no-store', headers: { Accept: 'application/json' } })
      .then(async response => {
        const payload = await response.json()
        if (!response.ok) throw new Error(payload.error || `Could not load ${category === 'skill' ? 'Skills' : 'Bundles'}.`)
        if (active) setItems(Array.isArray(payload.items) ? (payload.items as ArtifactCardItem[]).filter(item => item.category === category) : [])
      })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load artifacts.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [dataSource, profileId, category, revision])

  const label = category === 'skill' ? 'Skills' : 'Bundles'
  return <section className="profile-artifacts" aria-label={label}>
    {session?.signedIn && (session.profileId === profileId || session.ownedProfileIds?.includes(profileId)) && <ArtifactAuthoring key={category} profileId={profileId} category={category} />}
    {loading ? <p role="status">Loading {label.toLowerCase()}…</p> : error ? <p role="alert">{error}</p> : items.length
      ? <div className="listing-grid">{items.map(item => <ArtifactCard key={item.id} artifact={{ ...item, author: item.author || { id: profileId, display_name: 'Open Practices contributor' } }} />)}</div>
      : <p className="profile-empty">No {label} published yet.</p>}
  </section>
}
