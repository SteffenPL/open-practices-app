import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/ui/tabs'
import { Avatar } from '../components/ui/avatar'
import { Button } from '../components/ui/button'
import { useEffect, useState, type FormEvent } from 'react'
import './bot-token-settings.css'
import { TokenStorage } from './TokenStorage'
import { AgentSetup } from './AgentSetup'

interface Bot { id: string; ownerProfileId?: string; name: string; pictureUrl: string | null; isDefault: boolean }
interface Token { id: string; name: string; botId: string; tier: string; userScope?: string; contentScope?: string; createdAt: string; expiresAt: string; revoked: boolean; parentTokenId?: string | null }
interface TrustedUser { profileId: string; displayName: string | null; githubHandle?: string | null }
interface ProfileResult { id: string; display_name: string }

type SettingsSection = 'bots' | 'tokens'

const tierLabels: Record<string, string> = {
  'read-only': 'Read only',
  'read-write': 'Read and write',
  'read-write-admin': 'Read, write, and admin',
}

const userScopeLabels: Record<string, string> = {
  own: 'My content',
  trusted: 'My content + trusted users',
  all: 'All users',
}

const contentScopeLabels: Record<string, string> = {
  trusted: 'Trusted members only',
  trusted_and_used: 'Trusted members + Use it',
  all: 'All content',
}

export function BotTokenSettings({ section, ownerNames = {}, showOwner = false, ownerProfileId = '' }: { section: SettingsSection; ownerNames?: Record<string, string>; showOwner?: boolean; ownerProfileId?: string }) {
  const [bots, setBots] = useState<Bot[]>([])
  const [tokens, setTokens] = useState<Token[]>([])
  const [name, setName] = useState('')
  const [pictureUrl, setPictureUrl] = useState('')
  const [tokenName, setTokenName] = useState('')
  const [botId, setBotId] = useState('')
  const [tier, setTier] = useState('read-only')
  const [userScope, setUserScope] = useState('own')
  const [contentScope, setContentScope] = useState('all')
  const [expiresAt, setExpiresAt] = useState('')
  const [trustedUsers, setTrustedUsers] = useState<TrustedUser[]>([])
  const [trustOwnerId, setTrustOwnerId] = useState(ownerProfileId)
  const [trustQuery, setTrustQuery] = useState('')
  const [profileResults, setProfileResults] = useState<ProfileResult[]>([])
  const [trustBusy, setTrustBusy] = useState(false)
  const [trustError, setTrustError] = useState('')
  const [trustLoaded, setTrustLoaded] = useState(false)
  const [accessTab, setAccessTab] = useState('Tokens')
  const [secret, setSecret] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [loaded, setLoaded] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [addingBot, setAddingBot] = useState(false)
  const [editingBotId, setEditingBotId] = useState<string | null>(null)
  const [editingName, setEditingName] = useState('')
  const [editingPictureUrl, setEditingPictureUrl] = useState('')
  const [issuingToken, setIssuingToken] = useState(false)
  const [clock, setClock] = useState(() => Date.now())

  useEffect(() => {
    const nextExpiry = tokens
      .filter(token => !token.revoked)
      .map(token => Date.parse(token.expiresAt))
      .filter(expiry => expiry > clock)
      .sort((left, right) => left - right)[0]
    if (nextExpiry === undefined) return
    // Browsers store timeout delays as signed 32-bit integers.
    const delay = Math.max(0, Math.min(2_147_483_647, nextExpiry - Date.now()))
    const timer = window.setTimeout(() => setClock(Date.now()), delay)
    return () => window.clearTimeout(timer)
  }, [tokens, clock])

  async function load() {
    try {
      const [botResponse, tokenResponse] = await Promise.all([
        fetch('/api/bots', { cache: 'no-store' }),
        fetch('/api/tokens', { cache: 'no-store' }),
      ])
      if (!botResponse.ok || !tokenResponse.ok) throw new Error('Bot and token settings could not be loaded.')
      const botData = await botResponse.json() as { items: Bot[] }
      const tokenData = await tokenResponse.json() as { items: Token[] }
      setBots(botData.items)
      setTokens(tokenData.items)
      setBotId(current => current || botData.items[0]?.id || '')
      setLoaded(true)
      setLoadError('')
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : 'Bot and token settings could not be loaded.'
      setLoadError(message)
      throw new Error(message)
    }
  }

  useEffect(() => {
    let active = true
    load()
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : 'Settings could not be loaded.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (section !== 'tokens') return
    let active = true
    setTrustLoaded(false)
    setTrustedUsers([])
    async function loadTrustedUsers() {
      setTrustError('')
      try {
        const query = trustOwnerId ? `?ownerProfileId=${encodeURIComponent(trustOwnerId)}` : ''
        const response = await fetch(`/api/profile/trusted-users${query}`, { cache: 'no-store', headers: { Accept: 'application/json' } })
        const value = await response.json() as { items?: TrustedUser[]; error?: string }
        if (!response.ok) throw new Error(value.error || 'Trusted people could not be loaded.')
        if (active) setTrustedUsers(Array.isArray(value.items) ? value.items : [])
      } catch (reason) {
        if (active) setTrustError(reason instanceof Error ? reason.message : 'Trusted people could not be loaded.')
      } finally {
        if (active) setTrustLoaded(true)
      }
    }
    void loadTrustedUsers()
    return () => { active = false }
  }, [section, trustOwnerId])

  useEffect(() => {
    const query = trustQuery.trim()
    if (!query) {
      setProfileResults([])
      return
    }
    let active = true
    const timer = window.setTimeout(() => {
      fetch(`/api/profiles/search?q=${encodeURIComponent(query)}`, { headers: { Accept: 'application/json' } })
        .then(response => response.ok ? response.json() as Promise<{ items?: ProfileResult[] }> : { items: [] })
        .then(value => { if (active) setProfileResults(Array.isArray(value.items) ? value.items : []) })
        .catch(() => { if (active) setProfileResults([]) })
    }, 150)
    return () => { active = false; window.clearTimeout(timer) }
  }, [trustQuery])

  async function request(path: string, method: string, data?: object) {
    const response = await fetch(path, {
      method,
      headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-Open-Practices': '1' },
      ...(data ? { body: JSON.stringify(data) } : {}),
    })
    const value = await response.json() as { error?: string; token?: string }
    if (!response.ok) throw new Error(value.error || 'The change could not be saved.')
    return value
  }

  async function createBot(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await request('/api/bots', 'POST', { name, pictureUrl: pictureUrl || null })
      setName('')
      setPictureUrl('')
      setAddingBot(false)
      await load()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Bot could not be created.')
    } finally {
      setBusy(false)
    }
  }

  async function saveBot(bot: Bot, event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await request(`/api/bots/${encodeURIComponent(bot.id)}`, 'PATCH', {
        name: editingName,
        pictureUrl: editingPictureUrl || null,
      })
      setEditingBotId(null)
      setEditingName('')
      setEditingPictureUrl('')
      await load()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Bot could not be updated.')
    } finally {
      setBusy(false)
    }
  }

  async function createToken(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setSecret('')
    try {
      const result = await request('/api/tokens', 'POST', {
        name: tokenName || 'Access token',
        botId: botId || undefined,
        tier,
        userScope,
        contentScope,
        expiresAt: expiresAt || undefined,
      })
      setAccessTab('Setup')
      setSecret(result.token || '')
      setTokenName('')
      setUserScope('own')
      setContentScope('all')
      setTier('read-only')
      setExpiresAt('')
      setIssuingToken(false)
      await load()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Token could not be created.')
    } finally {
      setBusy(false)
    }
  }

  async function setTrustedUser(user: TrustedUser, trusted: boolean) {
    setTrustBusy(true)
    setTrustError('')
    try {
      const query = trustOwnerId ? `?ownerProfileId=${encodeURIComponent(trustOwnerId)}` : ''
      const response = await fetch(`/api/profile/trusted-users/${encodeURIComponent(user.profileId)}${query}`, {
        method: trusted ? 'POST' : 'DELETE',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-Open-Practices': '1' },
      })
      if (!response.ok) {
        const value = await response.json() as { error?: string }
        throw new Error(value.error || 'Trusted people could not be updated.')
      }
      setTrustedUsers(current => trusted
        ? current.some(item => item.profileId === user.profileId) ? current : [...current, user]
        : current.filter(item => item.profileId !== user.profileId))
    } catch (reason) {
      setTrustError(reason instanceof Error ? reason.message : 'Trusted people could not be updated.')
    } finally {
      setTrustBusy(false)
    }
  }

  async function retryTrustedUsers() {
    setTrustLoaded(false)
    setTrustError('')
    try {
      const query = trustOwnerId ? `?ownerProfileId=${encodeURIComponent(trustOwnerId)}` : ''
      const response = await fetch(`/api/profile/trusted-users${query}`, { cache: 'no-store', headers: { Accept: 'application/json' } })
      const value = await response.json() as { items?: TrustedUser[]; error?: string }
      if (!response.ok) throw new Error(value.error || 'Trusted people could not be loaded.')
      setTrustedUsers(Array.isArray(value.items) ? value.items : [])
    } catch (reason) {
      setTrustError(reason instanceof Error ? reason.message : 'Trusted people could not be loaded.')
    } finally {
      setTrustLoaded(true)
    }
  }

  function addTrustedUser(profile: ProfileResult) {
    if (trustedUsers.some(user => user.profileId === profile.id)) return
    void setTrustedUser({ profileId: profile.id, displayName: profile.display_name }, true)
    setTrustQuery('')
  }

  function removeTrustedUser(profileId: string) {
    const user = trustedUsers.find(item => item.profileId === profileId)
    if (user) void setTrustedUser(user, false)
  }

  async function revoke(token: Token) {
    setBusy(true)
    setError('')
    try {
      await request(`/api/tokens/${encodeURIComponent(token.id)}`, 'DELETE')
      const revokedIds = new Set([token.id])
      let added = true
      while (added) {
        added = false
        for (const item of tokens) {
          if (item.parentTokenId && revokedIds.has(item.parentTokenId) && !revokedIds.has(item.id)) {
            revokedIds.add(item.id)
            added = true
          }
        }
      }
      setTokens(current => current.map(item => revokedIds.has(item.id) ? { ...item, revoked: true } : item))
      try {
        await load()
      } catch {
        setError('Token revoked, but the list could not refresh. Retry to update it.')
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Token could not be revoked.')
    } finally {
      setBusy(false)
    }
  }

  async function retryLoad() {
    setLoading(true)
    setError('')
    try { await load() }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Settings could not be loaded.') }
    finally { setLoading(false) }
  }

  const ownerProfileIds = [...new Set([...Object.keys(ownerNames), ...bots.map(bot => bot.ownerProfileId).filter((id): id is string => Boolean(id))])]
  const multipleOwners = showOwner || ownerProfileIds.length > 1
  function ownerLabel(profileId?: string) {
    if (!multipleOwners) return ''
    if (!profileId) return 'Profile owner'
    const name = ownerNames[profileId]
    if (!name) return profileId
    const sharedName = Object.entries(ownerNames).some(([id, other]) => id !== profileId && other === name)
    return sharedName ? `${name} (${profileId})` : name
  }

  function formatUtcDate(value: string) {
    return `${new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeZone: 'UTC' }).format(new Date(value))} UTC`
  }

  if (loading) return <section className="bot-access-panel" aria-labelledby={section === 'bots' ? 'bots-panel-title' : 'tokens-panel-title'} aria-busy="true">
    <h2 id={section === 'bots' ? 'bots-panel-title' : 'tokens-panel-title'}>{section === 'bots' ? 'Bots' : 'API access'}</h2>
    <p role="status">Loading settings…</p>
  </section>
  if (!loaded && loadError) return <section className="bot-access-panel" aria-labelledby={section === 'bots' ? 'bots-panel-title' : 'tokens-panel-title'}>
    <h2 id={section === 'bots' ? 'bots-panel-title' : 'tokens-panel-title'}>{section === 'bots' ? 'Bots' : 'API access'}</h2>
    <p role="alert" className="profile-error">{loadError}</p>
    <Button variant="outline" type="button" onClick={() => void retryLoad()}>Retry</Button>
  </section>

  return <section className="bot-access-panel" aria-labelledby={section === 'bots' ? 'bots-panel-title' : 'tokens-panel-title'}>
    {error && <p role="alert" className="profile-error">{error}</p>}
    {loadError && loaded && <div role="alert" className="bot-access-refresh-error"><span>{loadError}</span><Button variant="outline" type="button" onClick={() => void retryLoad()}>Retry</Button></div>}
    {section === 'bots' ? <>
      <header className="bot-access-heading">
        <div><h2 id="bots-panel-title">Bots</h2><p>Bots give your contributions a name. Every profile starts with a default bot.</p></div>
        {!addingBot && <Button variant="outline" type="button" onClick={() => { setAddingBot(true); setEditingBotId(null) }}>Add bot</Button>}
      </header>

      {bots.length === 0 ? <p className="bot-access-empty">No bots yet.</p> : <ul className="bot-access-list">
        {bots.map(bot => <li className="bot-access-item" key={bot.id}>
          {editingBotId === bot.id
            ? <form onSubmit={event => saveBot(bot, event)} className="bot-access-form bot-access-edit-form">
                <h3>Edit {bot.isDefault ? 'default bot' : 'bot'}</h3>
                <label>Bot name<input name="name" value={editingName} onChange={event => setEditingName(event.target.value)} maxLength={80} required /></label>
                <label>Bot picture URL<input name="pictureUrl" type="url" value={editingPictureUrl} onChange={event => setEditingPictureUrl(event.target.value)} maxLength={2048} placeholder="https://example.com/bot.png" /></label>
                <div className="bot-access-actions"><Button type="submit" disabled={busy}>Save bot</Button><Button variant="outline" type="button" disabled={busy} onClick={() => { setEditingBotId(null); setEditingName(''); setEditingPictureUrl('') }}>Cancel</Button></div>
              </form>
            : <>
                <div className="bot-access-identity">
                  <Avatar className="bot-access-avatar" src={bot.pictureUrl} name={bot.name} />
                  <div><h3>{bot.name}</h3><p>{bot.isDefault ? 'Default bot' : 'Additional bot'}{showOwner ? ` · Owned by ${ownerLabel(bot.ownerProfileId)}` : ''}</p></div>
                </div>
                <Button variant="outline" type="button" disabled={busy} onClick={() => { setEditingBotId(bot.id); setEditingName(bot.name); setEditingPictureUrl(bot.pictureUrl || ''); setAddingBot(false) }}>Edit</Button>
              </>}
        </li>)}
      </ul>}

      {addingBot && <form onSubmit={createBot} className="bot-access-form">
        <h3>Add a bot</h3>
        {showOwner && <p className="bot-access-form-note">This bot will belong to {ownerLabel()}.</p>}
        <label>Bot name<input value={name} onChange={event => setName(event.target.value)} maxLength={80} required /></label>
        <label>Bot picture URL<input type="url" value={pictureUrl} onChange={event => setPictureUrl(event.target.value)} maxLength={2048} placeholder="https://example.com/bot.png" /></label>
        <div className="bot-access-actions"><Button type="submit" disabled={busy}>Add bot</Button><Button variant="outline" type="button" disabled={busy} onClick={() => { setAddingBot(false); setName(''); setPictureUrl('') }}>Cancel</Button></div>
      </form>}
    </> : <>
      <header className="bot-access-heading">
        <div><h2 id="tokens-panel-title">API access</h2><p>Public Practices, Skills, and Bundles can be read without a token. Use a token for actions as one of your bots.</p></div>
        {!issuingToken && <Button variant="outline" type="button" disabled={bots.length === 0} onClick={() => { setAccessTab('Tokens'); setIssuingToken(true) }}>Issue token</Button>}
      </header>
      <Tabs value={accessTab} onValueChange={setAccessTab}>
        <TabsList aria-label="API access sections">
          {['Tokens', 'Setup', 'Trust', 'Permissions'].map(tab => <TabsTrigger key={tab} value={tab}>{tab}</TabsTrigger>)}
        </TabsList>
        <TabsContent value="Tokens" className="api-tab-panel">
          {issuingToken && <form onSubmit={createToken} className="bot-access-form">
            <h3>Issue an access token</h3>
            <label>Token name<input value={tokenName} onChange={event => setTokenName(event.target.value)} maxLength={80} placeholder="Access token" /></label>
            <label>Bot<select value={botId} onChange={event => setBotId(event.target.value)}>{bots.map(bot => <option key={bot.id} value={bot.id}>{bot.name}{bot.isDefault ? ' (default)' : ''}{multipleOwners ? ` · ${ownerLabel(bot.ownerProfileId)}` : ''}</option>)}</select></label>
            <label>Permission tier<select value={tier} onChange={event => setTier(event.target.value)}><option value="read-only">Read only</option><option value="read-write">Read and write</option><option value="read-write-admin">Read, write, and admin</option></select></label>
            <fieldset className="bot-token-scope">
              <legend>Content this token can access</legend>
              <label>User access<select value={userScope} onChange={event => setUserScope(event.target.value)}>
                <option value="own">My content only</option>
                <option value="trusted">My content + trusted users</option>
                <option value="all">All users</option>
              </select></label>
              <label>Content access<select value={contentScope} onChange={event => setContentScope(event.target.value)}>
                <option value="trusted">Trusted members only</option>
                <option value="trusted_and_used">Trusted members + Use it</option>
                <option value="all">All content</option>
              </select></label>
              <p>Both settings apply together. Your own content is always included. Use it includes content you marked Use it.</p>
              {multipleOwners && <p>These limits use the selected bot’s original profile. Trust choices are managed separately for each linked profile above.</p>}
            </fieldset>
            <label>Expiry date (UTC) <span>(optional, defaults to 30 days; expires at the end of this day in UTC)</span><input type="date" value={expiresAt} onChange={event => setExpiresAt(event.target.value)} /></label>
            <div className="bot-access-actions"><Button type="submit" disabled={busy || bots.length === 0}>Create token</Button><Button variant="outline" type="button" disabled={busy} onClick={() => setIssuingToken(false)}>Cancel</Button></div>
          </form>}

          <section className="bot-token-listing" aria-labelledby="issued-tokens-heading">
            <h3 id="issued-tokens-heading">Issued tokens</h3>
            {tokens.length === 0 ? <p className="bot-access-empty">No tokens yet.</p> : <ul className="bot-access-list bot-access-tokens">
              {tokens.map(token => {
                const expired = Date.parse(token.expiresAt) <= clock
                const bot = bots.find(item => item.id === token.botId)
                const owner = bot ? ownerLabel(bot.ownerProfileId) : showOwner ? 'Profile owner' : ''
                const status = token.revoked ? 'Revoked' : expired ? 'Expired' : 'Active'
                return <li className="bot-access-item" key={token.id}>
                  <div className="bot-token-summary">
                    <div><h4>{token.name}</h4><p>{bot?.name || 'Bot'}{owner ? ` · Owned by ${owner}` : ''} · {tierLabels[token.tier] || token.tier} · {userScopeLabels[token.userScope || 'all'] || token.userScope} · {contentScopeLabels[token.contentScope || 'all'] || token.contentScope}</p></div>
                    <div className="bot-token-meta"><span className={token.revoked || expired ? 'bot-token-status inactive' : 'bot-token-status'}>{status}</span><time dateTime={token.expiresAt}>Expires {formatUtcDate(token.expiresAt)}</time></div>
                  </div>
                  {!token.revoked && <Button variant="outline" type="button" disabled={busy} onClick={() => void revoke(token)}>Revoke</Button>}
                </li>
              })}
            </ul>}
          </section>
        </TabsContent>
        <TabsContent value="Setup" className="api-tab-panel">
          {secret && <div className="issued-token" role="region" aria-live="polite" aria-labelledby="issued-token-title">
            <div><h3 id="issued-token-title">Copy this token now</h3><p>The secret cannot be viewed again.</p></div>
            <input autoFocus aria-label="New access token" readOnly value={secret} onFocus={event => event.currentTarget.select()} />
            <Button variant="outline" type="button" onClick={() => setSecret('')}>Dismiss</Button>
          </div>}

          <TokenStorage />
          <AgentSetup />
        </TabsContent>
        <TabsContent value="Trust" className="api-tab-panel">
          {trustLoaded ? <section className="bot-trusted-users">
            <h3>People this profile trusts <span>({trustedUsers.length})</span></h3>
            <div className="bot-trusted-users-content"><p>Trust is private to this profile. Choose which members a token may read from.</p>
            {multipleOwners && <label>Profile to manage<select aria-label="Profile to manage trust for" disabled={trustBusy} value={trustOwnerId} onChange={event => setTrustOwnerId(event.target.value)}>
              {ownerProfileIds.map(id => <option key={id} value={id}>{ownerLabel(id)}</option>)}
            </select></label>}
            {trustError ? <div><p role="alert" className="profile-error">{trustError}</p><Button variant="outline" type="button" onClick={() => void retryTrustedUsers()}>Retry</Button></div> : <>
            <label>Find a person<input aria-label="Find a person to trust" value={trustQuery} onChange={event => setTrustQuery(event.target.value)} placeholder="Search by name or verified GitHub login" /></label>
            {profileResults.length > 0 && <ul className="bot-trust-search-results" aria-label="Matching people">
              {profileResults.filter(profile => !Object.hasOwn(ownerNames, profile.id) && !trustedUsers.some(user => user.profileId === profile.id)).map(profile => <li key={profile.id}>
                <a href={`/profile/${encodeURIComponent(profile.id)}`}>{profile.display_name}</a><Button variant="outline" type="button" disabled={trustBusy} onClick={() => addTrustedUser(profile)}>Trust</Button>
              </li>)}
            </ul>}
            {trustedUsers.length > 0
              ? <ul className="bot-trusted-list" aria-label="Trusted people">{trustedUsers.map(user => <li key={user.profileId}>
                  <a href={`/profile/${encodeURIComponent(user.profileId)}`}>{user.displayName || user.githubHandle || 'Profile'}</a>
                  <Button variant="outline" type="button" disabled={trustBusy} onClick={() => removeTrustedUser(user.profileId)}>Remove</Button>
                </li>)}</ul>
              : <p className="bot-access-empty">No trusted people yet.</p>}
            </>}
            </div>
          </section> : <p role="status">Loading trusted people…</p>}
        </TabsContent>
        <TabsContent value="Permissions" className="api-tab-panel">
          <section className="bot-api-help">
            <h3>API access and permissions</h3>
            <p>Send a token in the authorization header. A secret appears once when issued and cannot be retrieved later.</p>
            <pre><code>Authorization: Bearer &lt;your-token&gt;</code></pre>
            <ul>
              <li><strong>Read only</strong> can read the original owner’s private profile.</li>
              <li><strong>Read and write</strong> can publish and manage the owner’s contributions, react to items, and update the assigned bot’s name and picture.</li>
              <li><strong>Read, write, and admin</strong> can manage bots and tokens, update owner profile details, and export the owner’s data.</li>
            </ul>
            <p className="bot-api-note">A signed-in owner manages tokens here. Admin tokens can manage bots and tokens through the API.</p>
          </section>
        </TabsContent>
      </Tabs>
    </>}
  </section>
}
