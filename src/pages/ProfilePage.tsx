import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import './profile.css'
import { ListingCollection } from './ListingCollection'
import { UsedPractices } from './UsedPractices'

interface ProfileIdentity {
  id: string
  displayName: string | null
  githubHandle: string | null
  pictureUrl: string | null
}

export function ProfilePage() {
  const { profileId = '' } = useParams()
  const [profile, setProfile] = useState<ProfileIdentity | null>(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    let active = true
    setLoading(true)
    fetch(`/api/profile/${encodeURIComponent(profileId)}`, { cache: 'no-store', headers: { Accept: 'application/json' } })
      .then(async response => {
        if (!response.ok) throw new Error('Profile not found')
        return await response.json() as ProfileIdentity
      })
      .then(value => { if (active) setProfile(value) })
      .catch(() => { if (active) setProfile(null) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [profileId])

  return <main className="profile-page">
    {loading ? <p role="status">Loading profile…</p> : profile ? <section className="profile-identity" aria-label="Public profile">
      {profile.pictureUrl ? <img className="profile-picture" src={profile.pictureUrl} alt={profile.displayName || 'Profile'} /> : <span className="profile-picture profile-placeholder" aria-hidden="true">{profile.displayName?.trim().slice(0, 1).toUpperCase() || '◉'}</span>}
      <div>
        <h1>{profile.displayName?.trim() || 'Profile'}</h1>
        {profile.githubHandle && <p className="profile-github">@{profile.githubHandle.replace(/^@/, '')}</p>}
      </div>
    </section> : <p role="status">Profile not found.</p>}
    {!loading && profile && <><UsedPractices profileId={profile.id} /><ListingCollection profileId={profile.id} /></>}
  </main>
}
