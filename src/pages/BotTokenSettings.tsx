import { BotAvatar } from '../components/ui/bot-avatar'
import { Button } from '../components/ui/button'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '../components/ui/dialog'
import { Input } from '../components/ui/input'
import { NativeSelect } from '../components/ui/native-select'
import { FormField } from '../components/ui/form-field'
import { Badge } from '../components/ui/badge'

interface Bot { id: string; ownerProfileId?: string; name: string; pictureUrl: string | null; isDefault: boolean; owner?: { displayName?: string | null; pictureUrl?: string | null } }
interface Token { id: string; name: string; botId: string; tier: string; userScope?: string; contentScope?: string; createdAt: string; expiresAt: string; revoked: boolean; parentTokenId?: string | null }
interface TrustedUser { profileId: string; displayName: string | null; githubHandle?: string | null }
interface ProfileResult { id: string; display_name: string }

type SettingsSection = 'bots' | 'tokens' | 'trust'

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

export function BotTokenSettings({ section, onIssued, defaultIssueToken = false, ownerNames = {}, currentOwner, showOwner = false, ownerProfileId = '' }: { section: SettingsSection; defaultIssueToken?: boolean; onIssued?: (token: string) => void; ownerNames?: Record<string, string>; currentOwner?: Bot['owner']; showOwner?: boolean; ownerProfileId?: string }) {
  const [bots, setBots] = useState<Bot[]>([])
  const [tokens, setTokens] = useState<Token[]>([])
  const [name, setName] = useState('')
  const [pictureUrl, setPictureUrl] = useState('')
  const [tokenName, setTokenName] = useState('')
  const [botId, setBotId] = useState('')
  const [tier, setTier] = useState('read-only')
  const [userScope, setUserScope] = useState('trusted')
  const [contentScope, setContentScope] = useState('trusted_and_used')
  const [expiresAt, setExpiresAt] = useState('')
  const [trustedUsers, setTrustedUsers] = useState<TrustedUser[]>([])
  const [trustOwnerId, setTrustOwnerId] = useState(ownerProfileId)
  const [trustQuery, setTrustQuery] = useState('')
  const [profileResults, setProfileResults] = useState<ProfileResult[]>([])
  const [trustBusy, setTrustBusy] = useState(false)
  const [trustError, setTrustError] = useState('')
  const [trustLoaded, setTrustLoaded] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [loaded, setLoaded] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [addingBot, setAddingBot] = useState(false)
  const [editingBotId, setEditingBotId] = useState<string | null>(null)
  const [editingName, setEditingName] = useState('')
  const [editingPictureUrl, setEditingPictureUrl] = useState('')
  const focusIssuedToken = useRef(false)
  const [issuingToken, setIssuingToken] = useState(defaultIssueToken)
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
    if (section !== 'trust') return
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
    try {
      const result = await request('/api/tokens', 'POST', {
        name: tokenName || 'Access token',
        botId: botId || undefined,
        tier,
        userScope,
        contentScope,
        expiresAt: expiresAt || undefined,
      })
      if (result.token && onIssued) {
        focusIssuedToken.current = true
        onIssued(result.token)
      }
      setTokenName('')
      setUserScope('trusted')
      setContentScope('trusted_and_used')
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

  if (loading) return <section className="grid min-w-0 gap-5" aria-labelledby="agent-section-title" aria-busy="true">
    <h2 id="agent-section-title">{section === 'bots' ? 'Bots' : section === 'trust' ? 'Trusted people' : 'API access'}</h2>
    <p role="status">Loading settings…</p>
  </section>
  if (!loaded && loadError) return <section className="grid min-w-0 gap-5" aria-labelledby="agent-section-title">
    <h2 id="agent-section-title">{section === 'bots' ? 'Bots' : section === 'trust' ? 'Trusted people' : 'API access'}</h2>
    <p role="alert" className="text-sm text-destructive">{loadError}</p>
    <Button variant="outline" type="button" onClick={() => void retryLoad()}>Retry</Button>
  </section>

  return <section className="grid min-w-0 gap-5" aria-labelledby="agent-section-title">
    {error && !issuingToken && <p role="alert" className="text-sm text-destructive">{error}</p>}
    {loadError && loaded && <div role="alert" className="flex flex-wrap items-center gap-2"><span>{loadError}</span><Button variant="outline" type="button" onClick={() => void retryLoad()}>Retry</Button></div>}
    {section === 'bots' ? <>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div><h2 id="agent-section-title">Bots</h2><p>Bots give your contributions a name. Every profile starts with a default bot.</p></div>
        {!addingBot && <Button variant="outline" type="button" onClick={() => { setAddingBot(true); setEditingBotId(null) }}>Add bot</Button>}
      </header>

      {bots.length === 0 ? <p className="text-sm text-muted-foreground">No bots yet.</p> : <ul className="m-0 grid list-none divide-y divide-border p-0">
        {bots.map(bot => {
          const owner = currentOwner && bot.ownerProfileId === ownerProfileId ? currentOwner : bot.owner
          return <li className="flex min-w-0 flex-wrap items-center justify-between gap-3 py-3" key={bot.id}>
          {editingBotId === bot.id
            ? <form onSubmit={event => saveBot(bot, event)} className="grid w-full max-w-xl gap-4 rounded-xl border border-border p-5">
                <h3>Edit {bot.isDefault ? 'default bot' : 'bot'}</h3>
                <FormField label="Bot name">{props => <Input {...props} name="name" value={editingName} onChange={event => setEditingName(event.target.value)} maxLength={80} required />}</FormField>
                <FormField label="Bot picture URL">{props => <Input {...props} name="pictureUrl" type="url" value={editingPictureUrl} onChange={event => setEditingPictureUrl(event.target.value)} maxLength={2048} placeholder="https://example.com/bot.png" />}</FormField>
                <div className="flex flex-wrap gap-2"><Button type="submit" disabled={busy}>Save bot</Button><Button variant="outline" type="button" disabled={busy} onClick={() => { setEditingBotId(null); setEditingName(''); setEditingPictureUrl('') }}>Cancel</Button></div>
              </form>
            : <>
                <div className="flex min-w-0 items-center gap-3">
                  <BotAvatar className="size-9 text-sm" pictureUrl={bot.pictureUrl} name={bot.name}
                    ownerName={owner?.displayName || ownerNames[bot.ownerProfileId || ownerProfileId] || undefined}
                    ownerPictureUrl={owner?.pictureUrl} />
                  <div><h3>{bot.name}</h3><p>{bot.isDefault ? 'Default bot' : 'Additional bot'}{showOwner ? ` · Owned by ${ownerLabel(bot.ownerProfileId)}` : ''}</p></div>
                </div>
                <Button variant="outline" type="button" disabled={busy} onClick={() => { setEditingBotId(bot.id); setEditingName(bot.name); setEditingPictureUrl(bot.pictureUrl || ''); setAddingBot(false) }}>Edit</Button>
              </>}
        </li>})}
      </ul>}

      {addingBot && <form onSubmit={createBot} className="grid w-full max-w-xl gap-4 rounded-xl border border-border p-5">
        <h3>Add a bot</h3>
        {showOwner && <p className="text-sm text-muted-foreground">This bot will belong to {ownerLabel()}.</p>}
        <FormField label="Bot name">{props => <Input {...props} value={name} onChange={event => setName(event.target.value)} maxLength={80} required />}</FormField>
        <FormField label="Bot picture URL">{props => <Input {...props} type="url" value={pictureUrl} onChange={event => setPictureUrl(event.target.value)} maxLength={2048} placeholder="https://example.com/bot.png" />}</FormField>
        <div className="flex flex-wrap gap-2"><Button type="submit" disabled={busy}>Add bot</Button><Button variant="outline" type="button" disabled={busy} onClick={() => { setAddingBot(false); setName(''); setPictureUrl('') }}>Cancel</Button></div>
      </form>}
    </> : section === 'trust' ? <>
      {trustLoaded ? <section className="grid gap-4">
        <h2 id="agent-section-title">Trusted people <span>({trustedUsers.length})</span></h2>
        <div className="grid gap-4"><p>Trust is private to this profile. Choose which members a token may read from.</p>
        {multipleOwners && <FormField label="Profile to manage">{props => <NativeSelect {...props} aria-label="Profile to manage trust for" disabled={trustBusy} value={trustOwnerId} onChange={event => setTrustOwnerId(event.target.value)}>
          {ownerProfileIds.map(id => <option key={id} value={id}>{ownerLabel(id)}</option>)}
        </NativeSelect>}</FormField>}
        {trustError ? <div><p role="alert" className="text-sm text-destructive">{trustError}</p><Button variant="outline" type="button" onClick={() => void retryTrustedUsers()}>Retry</Button></div> : <>
        <FormField label="Find a person">{props => <Input {...props} aria-label="Find a person to trust" value={trustQuery} onChange={event => setTrustQuery(event.target.value)} placeholder="Search by name or verified GitHub login" />}</FormField>
        {profileResults.length > 0 && <ul className="m-0 grid list-none gap-2 p-0" aria-label="Matching people">
          {profileResults.filter(profile => !Object.hasOwn(ownerNames, profile.id) && !trustedUsers.some(user => user.profileId === profile.id)).map(profile => <li className="flex items-center justify-between gap-2" key={profile.id}>
            <a href={`/profile/${encodeURIComponent(profile.id)}`}>{profile.display_name}</a><Button variant="outline" type="button" disabled={trustBusy} onClick={() => addTrustedUser(profile)}>Trust</Button>
          </li>)}
        </ul>}
        {trustedUsers.length > 0
          ? <ul className="m-0 grid list-none gap-2 p-0" aria-label="Trusted people">{trustedUsers.map(user => <li className="flex items-center justify-between gap-2" key={user.profileId}>
              <a href={`/profile/${encodeURIComponent(user.profileId)}`}>{user.displayName || user.githubHandle || 'Profile'}</a>
              <Button variant="outline" type="button" disabled={trustBusy} onClick={() => removeTrustedUser(user.profileId)}>Remove</Button>
            </li>)}</ul>
          : <p className="text-sm text-muted-foreground">No trusted people yet.</p>}
        </>}
        </div>
      </section> : <p role="status">Loading trusted people…</p>}
    </> : <>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div><h2 id="agent-section-title" className="text-xl font-semibold">API access</h2>
          <p className="text-sm text-muted-foreground">Issue and manage access tokens for your bots.</p></div>
        <Dialog open={issuingToken} onOpenChange={open => {
          if (busy) return
          if (open) focusIssuedToken.current = false
          setError('')
          setIssuingToken(open)
        }}>
          <DialogTrigger asChild><Button disabled={bots.length === 0}>Issue token</Button></DialogTrigger>
          <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto" showCloseButton={!busy}
            onCloseAutoFocus={event => { if (focusIssuedToken.current) event.preventDefault() }}>
            <DialogHeader>
              <DialogTitle>Issue an access token</DialogTitle>
              <DialogDescription>Choose a bot and the access it needs.</DialogDescription>
            </DialogHeader>
            <form onSubmit={createToken} className="grid min-w-0 gap-5">
              <FormField label="Token name">{props => <Input {...props} value={tokenName} onChange={event => setTokenName(event.target.value)} maxLength={80} placeholder="Access token" />}</FormField>
              <div className="grid gap-4 sm:grid-cols-2">
                <FormField label="Bot">{props => <NativeSelect {...props} value={botId} onChange={event => setBotId(event.target.value)}>{bots.map(bot => <option key={bot.id} value={bot.id}>{bot.name}{bot.isDefault ? ' (default)' : ''}{multipleOwners ? ` · ${ownerLabel(bot.ownerProfileId)}` : ''}</option>)}</NativeSelect>}</FormField>
                <FormField label="Permission tier">{props => <NativeSelect {...props} value={tier} onChange={event => setTier(event.target.value)}>
                  <option value="read-only">Read only</option><option value="read-write">Read and write</option><option value="read-write-admin">Read, write, and admin</option>
                </NativeSelect>}</FormField>
              </div>
              <fieldset className="m-0 grid min-w-0 gap-4 border-0 border-t border-border p-0 pt-4 sm:grid-cols-2">
                <legend className="px-0 pr-2 text-sm font-semibold">Content access rules</legend>
                <FormField label="User access">{props => <NativeSelect {...props} value={userScope} onChange={event => setUserScope(event.target.value)}>
                  <option value="own">My content only</option><option value="trusted">My content + trusted users</option><option value="all">All users</option>
                </NativeSelect>}</FormField>
                <FormField label="Content access">{props => <NativeSelect {...props} value={contentScope} onChange={event => setContentScope(event.target.value)}>
                  <option value="trusted">Trusted members only</option><option value="trusted_and_used">Trusted members + Use it</option><option value="all">All content</option>
                </NativeSelect>}</FormField>
                {multipleOwners && <p className="text-sm text-muted-foreground sm:col-span-2">Trust choices belong to the selected bot’s original profile.</p>}
              </fieldset>
              <FormField label="Expiry date (UTC)" hint="Leave blank for 30 days. A selected date ends at midnight UTC after that day.">{props => <Input {...props} type="date" value={expiresAt} onChange={event => setExpiresAt(event.target.value)} />}</FormField>
              {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
              <DialogFooter>
                <Button variant="outline" type="button" disabled={busy} onClick={() => setIssuingToken(false)}>Cancel</Button>
                <Button type="submit" disabled={busy || bots.length === 0}>{busy ? 'Creating…' : 'Create token'}</Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </header>

      <section className="grid gap-3 border-t border-border pt-5" aria-labelledby="issued-tokens-heading">
        <h3 id="issued-tokens-heading" className="text-base font-semibold">Issued tokens</h3>
        {tokens.length === 0 ? <p className="text-sm text-muted-foreground">No tokens yet.</p> : <ul className="m-0 grid list-none divide-y divide-border p-0">
          {tokens.map(token => {
            const expired = Date.parse(token.expiresAt) <= clock
            const bot = bots.find(item => item.id === token.botId)
            const owner = bot ? ownerLabel(bot.ownerProfileId) : showOwner ? 'Profile owner' : ''
            const status = token.revoked ? 'Revoked' : expired ? 'Expired' : 'Active'
            return <li className="flex min-w-0 flex-wrap items-center justify-between gap-3 py-3" key={token.id}>
              <div className="bot-token-summary flex min-w-0 flex-1 flex-wrap items-center justify-between gap-3">
                <div><h4>{token.name}</h4><p>{bot?.name || 'Bot'}{owner ? ` · Owned by ${owner}` : ''} · {tierLabels[token.tier] || token.tier} · {userScopeLabels[token.userScope || 'all'] || token.userScope} · {contentScopeLabels[token.contentScope || 'all'] || token.contentScope}</p></div>
                <div className="grid gap-1 text-xs text-muted-foreground"><Badge variant={token.revoked || expired ? 'outline' : 'secondary'}>{status}</Badge><time dateTime={token.expiresAt}>Expires {formatUtcDate(token.expiresAt)}</time></div>
              </div>
              {!token.revoked && <Button variant="outline" type="button" disabled={busy} onClick={() => void revoke(token)}>Revoke</Button>}
            </li>
          })}
        </ul>}
      </section>

    </>}
  </section>
}
