import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'
import './profile.css'
import { BotTokenSettings } from './BotTokenSettings'

interface ProfileIdentity {
  id: string
  displayName: string | null
  githubHandle: string | null
  pictureUrl: string | null
}

export function ProfileSettingsPage() {
  const { session, loading: sessionLoading, refresh } = usePublicSession()
  const [profile, setProfile] = useState<ProfileIdentity | null>(null)
  const [displayName, setDisplayName] = useState('')
  const [pictureUrl, setPictureUrl] = useState('')
  const [githubHandle, setGithubHandle] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    if (sessionLoading || !session?.signedIn) {
      if (!sessionLoading) setLoading(false)
      return
    }
    let active = true
    fetch('/api/profile', { cache: 'no-store', headers: { Accept: 'application/json' } })
      .then(async response => {
        if (!response.ok) throw new Error('Settings could not be loaded.')
        return await response.json() as ProfileIdentity
      })
      .then(value => {
        if (!active) return
        setProfile(value)
        setDisplayName(value.displayName || '')
        setPictureUrl(value.pictureUrl || '')
        setGithubHandle(value.githubHandle || '')
      })
      .catch(() => { if (active) setError('Settings could not be loaded. Please reload the page.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [session?.signedIn, sessionLoading])

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setSaved(false)
    try {
      const response = await fetch('/api/profile', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Open-Practices': '1' },
        body: JSON.stringify({ displayName, pictureUrl, githubHandle }),
      })
      const value = await response.json() as ProfileIdentity & { error?: string }
      if (!response.ok) throw new Error(value.error || 'Changes could not be saved.')
      setProfile(value)
      setDisplayName(value.displayName || '')
      setPictureUrl(value.pictureUrl || '')
      setGithubHandle(value.githubHandle || '')
      setSaved(true)
      await refresh()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Changes could not be saved.')
    } finally {
      setSaving(false)
    }
  }

  if (sessionLoading || loading) return <main className="profile-page"><p role="status">Loading settings…</p></main>
  if (!session?.signedIn) return <main className="profile-page"><h1>Profile settings</h1><p>Sign in to manage your profile.</p><a href="/auth/google/start">Sign in</a></main>
  if (!profile && error) return <main className="profile-page"><h1>Profile settings</h1><p role="alert">{error}</p></main>

  return <main className="profile-page settings-page">
    <header><h1>Profile settings</h1><p>Choose how your public profile appears.</p></header>
    {profile && <p><Link to={`/profile/${encodeURIComponent(profile.id)}`}>View your public profile</Link></p>}
    <form onSubmit={save} className="profile-settings-form">
      <label>Display name<input aria-label="Display name" value={displayName} maxLength={80} required onChange={event => setDisplayName(event.target.value)} /></label>
      <label>Profile picture URL<input aria-label="Profile picture URL" type="url" value={pictureUrl} maxLength={2048} onChange={event => setPictureUrl(event.target.value)} placeholder="https://example.com/photo.png" /></label>
      <label>GitHub handle<input aria-label="GitHub handle" value={githubHandle} maxLength={39} onChange={event => setGithubHandle(event.target.value.replace(/^@/, ''))} placeholder="octocat" /></label>
      <p className="profile-note">GitHub handles are self-reported and are not verified. Adding a handle does not list repositories.</p>
      {error && <p role="alert" className="profile-error">{error}</p>}
      {saved && <p role="status">Profile updated.</p>}
      <button className="primary" type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save changes'}</button>
    </form>
    <BotTokenSettings />
  </main>
}
