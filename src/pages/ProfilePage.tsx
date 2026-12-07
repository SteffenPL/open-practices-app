import { ActorIdentity, type ContributorIdentity } from './PracticeEditor'
import { useProfileRevision } from './useProfileRevision'
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useAppDataSource } from '../data/app-data-source'
import './profile.css'
import { ListingCollection } from './ListingCollection'
import { UsedPractices } from './UsedPractices'
import { PracticeCard, type PracticeItem } from './PracticeEditor'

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
    id: string; category: 'skill' | 'bundle'; name: string; title?: string; permalink?: string; sourceUrl?: string
    githubOwner: string; githubRepo: string; githubFolder: string
    author?: ContributorIdentity
  }
}

const tabs: { id: ProfileTab; label: string }[] = [
  { id: 'feed', label: 'Feed' }, { id: 'practices', label: 'Practices' },
  { id: 'skills', label: 'Skills' }, { id: 'bundles', label: 'Bundles' },
  { id: 'used', label: 'Used Practices' },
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
        {tab === 'skills' && <ListingCollection key="skill" profileId={profile.id} initialCategory="skill" showCategoryTabs={false} />}
        {tab === 'bundles' && <ListingCollection key="bundle" profileId={profile.id} initialCategory="bundle" showCategoryTabs={false} />}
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
  const dataSource = useAppDataSource()
  const time = <time dateTime={activity.at}>{new Date(activity.at).toLocaleString()}</time>
  if (activity.type === 'listing') {
    const item = activity.item as Extract<ProfileActivity['item'], { category: 'skill' | 'bundle' }>
    return <article className="profile-activity-entry">
      <p className="profile-activity-label">{item.author ? <><ActorIdentity person={item.author} /> listed</> : 'Listed'} a {item.category === 'skill' ? 'Skill' : 'Bundle'} {time}</p>
      <h2>{dataSource.mode === 'preview' ? <span title="Artifact detail is unavailable in preview">{item.title || item.name}</span> : <a href={item.permalink || `/artifacts/${item.id}`}>{item.title || item.name}</a>}</h2>
      {item.sourceUrl && <><p><a href={item.sourceUrl} target="_blank" rel="noreferrer">View on GitHub ↗</a></p>
      <p className="listing-attribution">Source: {item.githubOwner}/{item.githubRepo}{item.githubFolder ? `/${item.githubFolder}` : ''}</p></>}
    </article>
  }
  const item = activity.item as PracticeItem
  return <article className="profile-activity-entry">
    <p className="profile-activity-label">{activity.type === 'use' ? 'Started using a Practice' : 'Published a Practice'} {time}</p>
    <PracticeCard item={item} />
  </article>
}

function ProfilePractices({ profileId }: { profileId: string }) {
  const dataSource = useAppDataSource()
  const revision = useProfileRevision()
  const [items, setItems] = useState<PracticeItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    setLoading(true); setError('')
    dataSource.request(`/api/profile/${encodeURIComponent(profileId)}/practices`, { cache: 'no-store', headers: { Accept: 'application/json' } })
      .then(async response => {
        const payload = await response.json()
        if (!response.ok) throw new Error(payload.error || 'Could not load Practices.')
        if (active) setItems(Array.isArray(payload.items) ? payload.items as PracticeItem[] : [])
      })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load Practices.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [dataSource, profileId, revision])
  return <section className="profile-practices" aria-label="Published Practices">
    <h2>Practices</h2>
    {loading ? <p role="status">Loading Practices…</p> : error ? <p role="alert">{error}</p> : items.length ? items.map(item => <PracticeCard key={item.id} item={item} />) : <p className="profile-empty">No Practices published yet.</p>}
  </section>
}
