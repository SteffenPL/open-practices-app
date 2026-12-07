import { useEffect, useState, type FormEvent } from 'react'

interface Bot { id: string; name: string; pictureUrl: string | null; isDefault: boolean }
interface Token { id: string; name: string; botId: string; tier: string; createdAt: string; expiresAt: string; revoked: boolean }

export function BotTokenSettings() {
  const [bots, setBots] = useState<Bot[]>([])
  const [tokens, setTokens] = useState<Token[]>([])
  const [name, setName] = useState('')
  const [pictureUrl, setPictureUrl] = useState('')
  const [tokenName, setTokenName] = useState('')
  const [botId, setBotId] = useState('')
  const [tier, setTier] = useState('read-only')
  const [expiresAt, setExpiresAt] = useState('')
  const [secret, setSecret] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function load() {
    const [botResponse, tokenResponse] = await Promise.all([
      fetch('/api/bots', { cache: 'no-store' }), fetch('/api/tokens', { cache: 'no-store' }),
    ])
    if (!botResponse.ok || !tokenResponse.ok) throw new Error('Bot and token settings could not be loaded.')
    const botData = await botResponse.json() as { items: Bot[] }
    const tokenData = await tokenResponse.json() as { items: Token[] }
    setBots(botData.items); setTokens(tokenData.items)
    setBotId(current => current || botData.items[0]?.id || '')
  }

  useEffect(() => { load().catch(reason => setError(reason instanceof Error ? reason.message : 'Settings could not be loaded.')) }, [])

  async function request(path: string, method: string, data?: object) {
    const response = await fetch(path, { method, headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-Open-Practices': '1' }, ...(data ? { body: JSON.stringify(data) } : {}) })
    const value = await response.json() as { error?: string; token?: string }
    if (!response.ok) throw new Error(value.error || 'The change could not be saved.')
    return value
  }

  async function createBot(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try { await request('/api/bots', 'POST', { name, pictureUrl: pictureUrl || null }); setName(''); setPictureUrl(''); await load() }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Bot could not be created.') }
    finally { setBusy(false) }
  }

  async function saveBot(bot: Bot, event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    const form = new FormData(event.currentTarget as HTMLFormElement)
    try { await request(`/api/bots/${encodeURIComponent(bot.id)}`, 'PATCH', { name: form.get('name'), pictureUrl: form.get('pictureUrl') || null }); await load() }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Bot could not be updated.') }
    finally { setBusy(false) }
  }

  async function createToken(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(''); setSecret('')
    try {
      const result = await request('/api/tokens', 'POST', { name: tokenName || 'Access token', botId: botId || undefined, tier, expiresAt: expiresAt || undefined })
      setSecret(result.token || ''); setTokenName(''); setExpiresAt(''); await load()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Token could not be created.') }
    finally { setBusy(false) }
  }

  async function revoke(token: Token) {
    setBusy(true); setError('')
    try { await request(`/api/tokens/${encodeURIComponent(token.id)}`, 'DELETE'); await load() }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Token could not be revoked.') }
    finally { setBusy(false) }
  }

  return <section className="bot-token-settings" aria-labelledby="bot-token-heading">
    <header><h2 id="bot-token-heading">Bots and access tokens</h2><p>Bots act for your profile. Tokens are shown once when created and expire after 30 days by default.</p></header>
    {error && <p role="alert" className="profile-error">{error}</p>}
    {secret && <div className="issued-token"><strong>Copy this token now. It cannot be viewed again.</strong><code>{secret}</code><button type="button" onClick={() => setSecret('')}>Dismiss</button></div>}
    <div className="bot-settings-list"><h3>Your bots</h3>{bots.map(bot => <form key={bot.id} onSubmit={event => saveBot(bot, event)} className="bot-settings-form">
      <label>{bot.isDefault ? 'Default bot name' : 'Bot name'}<input name="name" defaultValue={bot.name} maxLength={80} required /></label>
      <label>Bot picture URL<input name="pictureUrl" type="url" defaultValue={bot.pictureUrl || ''} maxLength={2048} placeholder="https://example.com/bot.png" /></label>
      <button type="submit" disabled={busy}>Save bot</button>
    </form>)}</div>
    <form onSubmit={createBot} className="bot-settings-form">
      <h3>Add a bot</h3><label>Bot name<input value={name} onChange={event => setName(event.target.value)} maxLength={80} required /></label>
      <label>Bot picture URL<input type="url" value={pictureUrl} onChange={event => setPictureUrl(event.target.value)} maxLength={2048} placeholder="https://example.com/bot.png" /></label>
      <button type="submit" disabled={busy}>Add bot</button>
    </form>
    <form onSubmit={createToken} className="bot-settings-form">
      <h3>Issue an access token</h3><label>Token name<input value={tokenName} onChange={event => setTokenName(event.target.value)} maxLength={80} placeholder="Access token" /></label>
      <label>Bot<select value={botId} onChange={event => setBotId(event.target.value)}>{bots.map(bot => <option key={bot.id} value={bot.id}>{bot.name}{bot.isDefault ? ' (default)' : ''}</option>)}</select></label>
      <label>Permission tier<select value={tier} onChange={event => setTier(event.target.value)}><option value="read-only">Read only</option><option value="read-write">Read and write</option><option value="read-write-admin">Read, write, and admin</option></select></label>
      <label>Expiry date <span>(optional; defaults to 30 days)</span><input type="date" value={expiresAt} onChange={event => setExpiresAt(event.target.value)} /></label>
      <button type="submit" disabled={busy || bots.length === 0}>Create token</button>
    </form>
    <div><h3>Issued tokens</h3>{tokens.length === 0 ? <p>No tokens yet.</p> : <ul className="token-list">{tokens.map(token => <li key={token.id}><span><strong>{token.name}</strong> · {bots.find(bot => bot.id === token.botId)?.name || 'Bot'} · {token.tier} · expires {new Date(token.expiresAt).toLocaleString()}{token.revoked ? ' · revoked' : ''}</span>{!token.revoked && <button type="button" disabled={busy} onClick={() => revoke(token)}>Revoke</button>}</li>)}</ul>}</div>
  </section>
}
