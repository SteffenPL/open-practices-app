import { AgentSetup } from './AgentSetup'
import { TokenStorage } from './TokenStorage'
import { Avatar } from '../components/ui/avatar'
import { Button } from '../components/ui/button'
import { useEffect, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'
import './profile.css'
import { BotTokenSettings } from './BotTokenSettings'
import { useAppDataSource } from '../data/app-data-source'
import './settings.css'

type SettingsTab = 'profile' | 'accounts' | 'bots' | 'api' | 'trust' | 'setup'

const settingsTabs: { id: SettingsTab; label: string }[] = [
  { id: 'profile', label: 'Profile' },
  { id: 'accounts', label: 'Accounts' },
  { id: 'bots', label: 'Bots' },
  { id: 'api', label: 'API access' },
  { id: 'setup', label: 'Agent setup' },
  { id: 'trust', label: 'Trusted people' },
]

function settingsTabFromSearch(search: string): SettingsTab {
  const requested = new URLSearchParams(search).get('tab')
  return settingsTabs.some(tab => tab.id === requested) ? requested as SettingsTab : 'profile'
}

interface ProfileIdentity {
  id: string
  displayName: string | null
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
  const [issuedToken, setIssuedToken] = useState('')
  const agentSection = activeTab === 'api' ? 'tokens' : activeTab === 'trust' ? 'trust' : 'bots'
  const showAgent = ['api', 'bots', 'trust'].includes(activeTab)
  const [agentSettingsMounted, setAgentSettingsMounted] = useState(() => ['bots', 'api', 'trust'].includes(settingsTabFromSearch(location.search)))
  const [scopeGeneration, setScopeGeneration] = useState(0)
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
      if (['bots', 'api', 'trust'].includes(nextTab)) setAgentSettingsMounted(true)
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
      setIssuedToken('')
      setScopeGeneration(current => current + 1)
      if (value.profile) {
        setProfile(value.profile)
        setDisplayName(value.profile.displayName || '')
        setPictureUrl(value.profile.pictureUrl || '')
      }
      await refreshGroup()
      await refresh()
    } catch (reason) {
      setGroupError(reason instanceof Error ? reason.message : 'Linked profiles could not be updated.')
    } finally { setGroupBusy(false) }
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
        body: JSON.stringify({ displayName, pictureUrl }),
      })
      const value = await response.json() as ProfileIdentity & { error?: string }
      if (!response.ok) throw new Error(value.error || 'Changes could not be saved.')
      setProfile(value)
      setDisplayName(value.displayName || '')
      setPictureUrl(value.pictureUrl || '')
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
      <Avatar className="settings-owner-avatar settings-owner-initial" src={profile?.pictureUrl} name={profile?.displayName} />
      <div><h1>Settings</h1><p>{profile?.displayName || 'Your profile'}</p></div>
    </div>
      {profile && <Link className="settings-public-link" to={`/profile/${encodeURIComponent(profile.id)}`}>View public profile</Link>}
    </header>
    <div className="settings-layout">
      <nav className="settings-nav" aria-label="Settings sections">
        {settingsTabs.map(tab => <Link key={tab.id} to={`?tab=${tab.id}`} aria-current={activeTab === tab.id ? 'page' : undefined}>{tab.label}</Link>)}
      </nav>
      <div className="settings-content">
      <section id="settings-panel-profile" className="settings-panel" hidden={activeTab !== 'profile'}>
      <h2>Public profile</h2>
      <p>These details appear beside your public contributions.</p>
      <form onSubmit={save} className="profile-settings-form">
        <label>Display name<input aria-label="Display name" value={displayName} maxLength={80} required onChange={event => setDisplayName(event.target.value)} /></label>
        <label>Profile picture URL<input aria-label="Profile picture URL" type="url" value={pictureUrl} maxLength={2048} onChange={event => setPictureUrl(event.target.value)} placeholder="https://example.com/photo.png" /></label>
        {error && <p role="alert" className="profile-error">{error}</p>}
        {saved && <p role="status">Profile updated.</p>}
        <Button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save changes'}</Button>
      </form>
      </section>
      <section id="settings-panel-accounts" className="settings-panel settings-account-panel" hidden={activeTab !== 'accounts'}>
        <div className="settings-section">
        <div className="settings-section-heading"><h2>GitHub account</h2><p>GitHub is optional. The shared profile shows its primary profile’s verified login, which also provides short Skill and Bundle addresses.</p></div>
        <div className="github-verification">
          <p>{verifiedGithub ? <>Connected as <strong>@{verifiedGithub}</strong>. This verifies your account only; it does not list repositories or imply repository ownership.</> : 'Verify control of your GitHub account to claim its current login.'}</p>
          {dataSource.mode === 'preview' ? <Button variant="outline" type="button" disabled title="GitHub verification is unavailable in preview">{verifiedGithub ? 'Disconnect GitHub' : 'Verify with GitHub'} · unavailable in preview</Button> : verifiedGithub ? <Button variant="outline" type="button" disabled={githubBusy} onClick={() => void disconnectGithub()}>{githubBusy ? 'Disconnecting…' : 'Disconnect GitHub'}</Button> : <Button asChild variant="outline"><a href="/auth/github/claim/start">Verify with GitHub</a></Button>}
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
          {!member.primary && <Button variant="outline" type="button" disabled={groupBusy || dataSource.mode === 'preview'} onClick={() => void groupAction('/api/profile/groups/primary', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ primaryId: member.id }) })}>Make primary</Button>}
          {members.length > 1 && <Button variant="outline" type="button" disabled={groupBusy || dataSource.mode === 'preview'} onClick={() => void groupAction(`/api/profile/groups/${encodeURIComponent(member.id)}`, { method: 'DELETE' })}>Unlink</Button>}
        </div>)}
        {dataSource.mode === 'preview' ? <Button variant="outline" type="button" disabled title="Account linking is unavailable in preview">Link another Google account · unavailable in preview</Button> : <Button asChild variant="outline"><a href="/auth/google/link/start">Link another Google account</a></Button>}
        {groupError && <p role="alert" className="profile-error">{groupError}</p>}
        </section>
        <section aria-labelledby="export-title" className="settings-section linked-profiles">
        <h2 id="export-title">Export your data</h2>
        <p>Download a JSON file with data from all currently linked profiles. Access token secrets are never included.</p>
        {dataSource.mode === 'preview' ? <Button variant="outline" type="button" disabled title="Data export is unavailable in preview">Download data export · unavailable in preview</Button> : <Button asChild variant="outline"><a href="/api/profile/export" download="open-practices-export.json">Download data export</a></Button>}
        </section>
      </section>
      <section className="settings-panel" hidden={activeTab !== 'setup'}>
        {activeTab === 'setup' && <>
          <h2>Agent setup</h2>
          {issuedToken && <div className="issued-token">
            <h3>Copy this token now</h3><p>The secret cannot be viewed again.</p>
            <input autoFocus aria-label="New access token" readOnly value={issuedToken} onFocus={event => event.currentTarget.select()} />
            <Button variant="outline" type="button" onClick={() => setIssuedToken('')}>Dismiss</Button>
          </div>}
          <TokenStorage /><AgentSetup />
        </>}
      </section>
      <section className="settings-panel" hidden={!showAgent}>
        {agentSettingsMounted && (dataSource.mode === 'preview' ? <p className="settings-unavailable">Bot and API access settings are unavailable in preview.</p> : <BotTokenSettings key={`${profile?.id || ''}-${scopeGeneration}`} section={agentSection} ownerNames={ownerNames} ownerProfileId={profile?.id} showOwner={members.length > 1} onIssued={token => {
          setIssuedToken(token)
          navigate('?tab=setup')
        }} />)}
      </section>
      </div>
    </div>
  </main>
}
