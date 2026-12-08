import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'
import './profile.css'
import { BotTokenSettings } from './BotTokenSettings'
import { useAppDataSource } from '../data/app-data-source'
import './settings.css'

type SettingsTab = 'profile' | 'accounts' | 'bots' | 'api'

const settingsTabs: { id: SettingsTab; label: string }[] = [
  { id: 'profile', label: 'Profile' },
  { id: 'accounts', label: 'Accounts' },
  { id: 'bots', label: 'Bots' },
  { id: 'api', label: 'API access' },
]

function settingsTabFromSearch(search: string): SettingsTab {
  const requested = new URLSearchParams(search).get('tab')
  return settingsTabs.some(tab => tab.id === requested) ? requested as SettingsTab : 'profile'
}

interface ProfileIdentity {
  id: string
  displayName: string | null
  githubHandle: string | null
  pictureUrl: string | null
}
interface GroupMember extends ProfileIdentity { primary: boolean }

export function ProfileSettingsPage() {
  const dataSource = useAppDataSource()
  const location = useLocation()
  const navigate = useNavigate()
  const { session, loading: sessionLoading, refresh } = usePublicSession()
  const [profile, setProfile] = useState<ProfileIdentity | null>(null)
  const [displayName, setDisplayName] = useState('')
  const [pictureUrl, setPictureUrl] = useState('')
  const [githubHandle, setGithubHandle] = useState('')
  const [verifiedGithub, setVerifiedGithub] = useState<string | null>(null)
  const [githubBusy, setGithubBusy] = useState(false)
  const [githubError, setGithubError] = useState('')
  const [githubStatusError, setGithubStatusError] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [members, setMembers] = useState<GroupMember[]>([])
  const [groupError, setGroupError] = useState('')
  const [groupBusy, setGroupBusy] = useState(false)
  const activeTab = settingsTabFromSearch(location.search)
  const [agentSettingsMounted, setAgentSettingsMounted] = useState(() => ['bots', 'api'].includes(settingsTabFromSearch(location.search)))
  const [scopeGeneration, setScopeGeneration] = useState(0)
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([])
  const [accountNotice, setAccountNotice] = useState('')
  const [accountNoticeError, setAccountNoticeError] = useState('')
  useEffect(() => {
    const params = new URLSearchParams(location.search)
    const linkError = params.get('linkError')
    const githubClaim = params.get('githubClaim')
    const githubClaimError = params.get('githubClaimError')
    const requestedTab = params.get('tab')
    if (!params.has('linkError') && !params.has('githubClaim') && !params.has('githubClaimError') && requestedTab) {
      const nextTab = settingsTabFromSearch(location.search)
      if (nextTab === 'bots' || nextTab === 'api') setAgentSettingsMounted(true)
    }
    if (linkError) {
      setGroupError(linkError)
    }
    if (githubClaim) {
      setAccountNotice('GitHub verification completed. The connected account is shown below.')
    }
    if (githubClaimError) {
      setAccountNoticeError(githubClaimError === 'already-claimed'
        ? 'That GitHub account is already connected to another profile.'
        : 'GitHub verification could not be completed. Please try again.')
    }
    if (linkError || githubClaim || githubClaimError) {
      navigate({ pathname: location.pathname, search: '?tab=accounts' }, { replace: true })
    }
  }, [location.pathname, location.search, navigate])

  useEffect(() => {
    if (sessionLoading || !session?.signedIn) {
      if (!sessionLoading) setLoading(false)
      return
    }
    let active = true
    dataSource.request('/api/profile', { cache: 'no-store', headers: { Accept: 'application/json' } })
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
  }, [dataSource, session?.signedIn, sessionLoading])

  useEffect(() => {
    if (!session?.signedIn) return
      dataSource.request('/api/profile/github-claim', { cache: 'no-store' })
      .then(async response => {
        const value = await response.json() as { verifiedLogin?: string | null }
        if (!response.ok) throw new Error('GitHub verification status could not be loaded.')
        setVerifiedGithub(value.verifiedLogin || null)
      })
      .catch(() => setGithubStatusError('GitHub verification status could not be loaded.'))
  }, [dataSource, session?.signedIn])

  async function disconnectGithub() {
    setGithubBusy(true); setGithubError(''); setAccountNotice(''); setAccountNoticeError('')
    try {
      const response = await dataSource.request('/api/profile/github-claim', { method: 'DELETE', headers: { 'X-Open-Practices': '1' } })
      const value = await response.json() as { error?: string }
      if (!response.ok) throw new Error(value.error || 'GitHub verification could not be disconnected.')
      setVerifiedGithub(null)
      setGithubStatusError('')
    } catch (reason) { setGithubError(reason instanceof Error ? reason.message : 'GitHub verification could not be disconnected.') }
    finally { setGithubBusy(false) }
  }

  async function refreshGroup() {
    const response = await dataSource.request('/api/profile/groups', { cache: 'no-store', headers: { Accept: 'application/json' } })
    const value = await response.json() as { members?: GroupMember[]; error?: string }
    if (!response.ok) throw new Error(value.error || 'Linked profiles could not be loaded.')
    setMembers(Array.isArray(value.members) ? value.members : [])
  }

  useEffect(() => {
    if (!session?.signedIn) return
    let active = true
    dataSource.request('/api/profile/groups', { cache: 'no-store', headers: { Accept: 'application/json' } })
      .then(async response => {
        const value = await response.json() as { members?: GroupMember[]; error?: string }
        if (!response.ok) throw new Error(value.error || 'Linked profiles could not be loaded.')
        if (active) {
          setMembers(Array.isArray(value.members) ? value.members : [])
        }
      })
      .catch(reason => {
        if (active) {
          setGroupError(reason instanceof Error ? reason.message : 'Linked profiles could not be loaded.')
        }
      })
    return () => { active = false }
  }, [dataSource, session?.signedIn])

  async function groupAction(url: string, init: RequestInit) {
    setGroupBusy(true)
    setGroupError('')
    try {
      const response = await dataSource.request(url, { ...init, headers: { Accept: 'application/json', 'X-Open-Practices': '1', ...(init.headers || {}) } })
      const value = await response.json() as { error?: string; profile?: ProfileIdentity }
      if (!response.ok) throw new Error(value.error || 'Linked profiles could not be updated.')
      setScopeGeneration(current => current + 1)
      if (value.profile) {
        setProfile(value.profile)
        setDisplayName(value.profile.displayName || '')
        setPictureUrl(value.profile.pictureUrl || '')
        setGithubHandle(value.profile.githubHandle || '')
      }
      await refreshGroup()
      await refresh()
    } catch (reason) {
      setGroupError(reason instanceof Error ? reason.message : 'Linked profiles could not be updated.')
    } finally { setGroupBusy(false) }
  }

  function handleTabKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    let nextIndex: number | null = null
    if (event.key === 'ArrowRight') nextIndex = (index + 1) % settingsTabs.length
    if (event.key === 'ArrowLeft') nextIndex = (index + settingsTabs.length - 1) % settingsTabs.length
    if (event.key === 'Home') nextIndex = 0
    if (event.key === 'End') nextIndex = settingsTabs.length - 1
    if (nextIndex === null) return
    event.preventDefault()
    const tab = settingsTabs[nextIndex]
    selectTab(tab.id)
    tabRefs.current[nextIndex]?.focus()
  }

  function selectTab(tab: SettingsTab) {
    if (tab === 'bots' || tab === 'api') setAgentSettingsMounted(true)
    const params = new URLSearchParams(location.search)
    params.delete('linkError')
    params.delete('githubClaim')
    params.delete('githubClaimError')
    params.set('tab', tab)
    navigate({ pathname: location.pathname, search: `?${params.toString()}` })
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setSaved(false)
    try {
      const response = await dataSource.request('/api/profile', {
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
      setMembers(current => current.map(member => member.id === value.id ? { ...member, ...value } : member))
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

  const ownerNames = Object.fromEntries([
    ...members.map(member => [member.id, member.displayName || 'Profile'] as const),
    ...(profile ? [[profile.id, profile.displayName || 'Profile'] as const] : []),
  ])

  return <main className="profile-page settings-page">
    <header className="settings-heading"><div className="settings-owner">
      {profile?.pictureUrl ? <img className="settings-owner-avatar" src={profile.pictureUrl} alt="" /> : <span className="settings-owner-avatar settings-owner-initial" aria-hidden="true">{profile?.displayName?.trim().slice(0, 1).toUpperCase() || '◉'}</span>}
      <div><h1>Settings</h1><p>{profile?.displayName || 'Your profile'}</p></div>
    </div>
      {profile && <Link className="settings-public-link" to={`/profile/${encodeURIComponent(profile.id)}`}>View public profile</Link>}
    </header>
    <div className="settings-tabs" role="tablist" aria-label="Settings sections">
      {settingsTabs.map((tab, index) => <button key={tab.id} ref={element => { tabRefs.current[index] = element }} type="button" role="tab"
        id={`settings-tab-${tab.id}`} aria-selected={activeTab === tab.id}
        aria-controls={tab.id === 'bots' || tab.id === 'api' ? 'settings-panel-agent' : `settings-panel-${tab.id}`}
        tabIndex={activeTab === tab.id ? 0 : -1} onClick={() => selectTab(tab.id)} onKeyDown={event => handleTabKeyDown(event, index)}>{tab.label}</button>)}
    </div>
    <section id="settings-panel-profile" className="settings-panel" role="tabpanel" aria-labelledby="settings-tab-profile" hidden={activeTab !== 'profile'}>
    <h2>Public profile</h2>
    <p>These details appear beside your public contributions.</p>
    <form onSubmit={save} className="profile-settings-form">
      <label>Display name<input aria-label="Display name" value={displayName} maxLength={80} required onChange={event => setDisplayName(event.target.value)} /></label>
      <label>Profile picture URL<input aria-label="Profile picture URL" type="url" value={pictureUrl} maxLength={2048} onChange={event => setPictureUrl(event.target.value)} placeholder="https://example.com/photo.png" /></label>
      <label>GitHub handle<input aria-label="GitHub handle" value={githubHandle} maxLength={39} onChange={event => setGithubHandle(event.target.value.replace(/^@/, ''))} placeholder="octocat" /></label>
      <p className="profile-note">GitHub handles are self-reported and are not verified. Adding a handle does not list repositories.</p>
      {error && <p role="alert" className="profile-error">{error}</p>}
      {saved && <p role="status">Profile updated.</p>}
      <button className="primary" type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save changes'}</button>
    </form>
    </section>
    <section id="settings-panel-accounts" className="settings-panel settings-account-panel" role="tabpanel" aria-labelledby="settings-tab-accounts" hidden={activeTab !== 'accounts'}>
      <div className="settings-section">
      <div className="settings-section-heading"><h2>GitHub account</h2><p>Verify a GitHub login to claim your short Skill and Bundle addresses. This does not establish repository ownership.</p></div>
      <div className="github-verification">
        <p>{verifiedGithub ? <>Connected as <strong>@{verifiedGithub}</strong>. This verifies your account only; it does not list repositories or imply repository ownership.</> : 'Verify control of your GitHub account to claim its current login.'}</p>
        {dataSource.mode === 'preview' ? <button type="button" disabled title="GitHub verification is unavailable in preview">{verifiedGithub ? 'Disconnect GitHub' : 'Verify with GitHub'} · unavailable in preview</button> : verifiedGithub ? <button type="button" disabled={githubBusy} onClick={() => void disconnectGithub()}>{githubBusy ? 'Disconnecting…' : 'Disconnect GitHub'}</button> : <a className="button-link" href="/auth/github/claim/start">Verify with GitHub</a>}
        {githubError && <p role="alert" className="profile-error">{githubError}</p>}
        {githubStatusError && <p role="alert" className="profile-error">{githubStatusError}</p>}
        {accountNotice && <p role="status">{accountNotice}</p>}
        {accountNoticeError && <p role="alert" className="profile-error">{accountNoticeError}</p>}
      </div>
      </div>
      <section aria-labelledby="linked-profiles-title" className="settings-section linked-profiles">
      <h2 id="linked-profiles-title">Linked profiles</h2>
      <p>Link another Google account after signing in to that account. Both identities must be verified with Google.</p>
      {members.map(member => <div className="linked-profile" key={member.id}>
        <span>{member.displayName || 'Profile'} {member.primary && <strong>(primary)</strong>}</span>
        {!member.primary && <button type="button" disabled={groupBusy || dataSource.mode === 'preview'} onClick={() => void groupAction('/api/profile/groups/primary', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ primaryId: member.id }) })}>Make primary</button>}
        {members.length > 1 && <button type="button" disabled={groupBusy || dataSource.mode === 'preview'} onClick={() => void groupAction(`/api/profile/groups/${encodeURIComponent(member.id)}`, { method: 'DELETE' })}>Unlink</button>}
      </div>)}
      {dataSource.mode === 'preview' ? <button type="button" disabled title="Account linking is unavailable in preview">Link another Google account · unavailable in preview</button> : <a className="button-link" href="/auth/google/link/start">Link another Google account</a>}
      {groupError && <p role="alert" className="profile-error">{groupError}</p>}
      </section>
      <section aria-labelledby="export-title" className="settings-section linked-profiles">
      <h2 id="export-title">Export your data</h2>
      <p>Download a JSON file with data from all currently linked profiles. Access token secrets are never included.</p>
      {dataSource.mode === 'preview' ? <button type="button" disabled title="Data export is unavailable in preview">Download data export · unavailable in preview</button> : <a className="button-link" href="/api/profile/export" download="open-practices-export.json">Download data export</a>}
      </section>
    </section>
    <section id="settings-panel-agent" className="settings-panel" role="tabpanel" aria-labelledby={`settings-tab-${activeTab === 'api' ? 'api' : 'bots'}`} hidden={activeTab !== 'bots' && activeTab !== 'api'}>
      {agentSettingsMounted && (dataSource.mode === 'preview' ? <p className="settings-unavailable">Bot and API access settings are unavailable in preview.</p> : <BotTokenSettings key={`${profile?.id || ''}-${scopeGeneration}`} section={activeTab === 'api' ? 'tokens' : 'bots'} ownerNames={ownerNames} ownerProfileId={profile?.id} showOwner={members.length > 1} />)}
    </section>
  </main>
}
