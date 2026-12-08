import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useLocation } from 'react-router-dom'
import { useAppDataSource } from '../data/app-data-source'
import { beginAtprotoLink, finishAtprotoLink, getAtprotoSession, signOutAtproto, syncAtprotoOutbox } from '../atproto/client'

type ATStatus = { linked: boolean; ready: boolean; did?: string; handle?: string; pending: number }

export function AtprotoSettings() {
  const source = useAppDataSource()
  const location = useLocation()
  const [state, setState] = useState<ATStatus | null>(null)
  const [handle, setHandle] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const atSession = getAtprotoSession()

  const load = useCallback(async () => {
    try {
      const response = await source.request('/api/atproto/status', {cache:'no-store',headers:{Accept:'application/json'}})
      const value = await response.json()
      if (!response.ok) throw new Error(value.error || 'AT Protocol status could not be loaded.')
      setState(value)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'AT Protocol status could not be loaded.') }
  }, [source])
  useEffect(() => { void load() }, [load])
  useEffect(() => {
    const query = new URLSearchParams(location.search)
    if (query.get('atproto') === 'connected') setNotice('Your AT Protocol identity is connected. Shared records will be written to its repository.')
    if (query.get('atprotoError')) setError('AT Protocol linking could not be completed. Try connecting again.')
  }, [location.search])

  async function connect(event?: FormEvent) {
    event?.preventDefault(); setBusy(true); setError(''); setNotice('')
    try {
      if (!atSession) {
        if (!handle.trim()) throw new Error('Enter your AT Protocol handle or DID.')
        await beginAtprotoLink(handle)
        return
      }
      await finishAtprotoLink(source.request)
      setHandle(''); setNotice(`Connected ${atSession.did}. Your next contributions will be saved to its AT repository.`)
      await load()
      const synced = await syncAtprotoOutbox(source.request)
      if (synced.pending > 0) setNotice(`${synced.pending} record${synced.pending === 1 ? '' : 's'} still waiting to sync.`)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'AT Protocol linking could not be completed.') }
    finally { setBusy(false) }
  }

  async function retry() {
    setBusy(true); setError('')
    try {
      const result = await syncAtprotoOutbox(source.request)
      await load()
      setNotice(result.pending ? `${result.pending} record${result.pending === 1 ? '' : 's'} still waiting to sync${result.error ? `: ${result.error}` : '.'}` : 'All queued records are published in your AT Protocol repository.')
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not sync queued records.') }
    finally { setBusy(false) }
  }

  async function unlink() {
    if (!window.confirm('Disconnect this AT Protocol account? Published records will remain in your AT repository. Unsynced records in Open Practices will be removed.')) return
    setBusy(true); setError('')
    try {
      const response = await source.request('/api/atproto/unlink',{method:'POST',credentials:'same-origin',headers:{Accept:'application/json'}})
      const value = await response.json()
      if (!response.ok) throw new Error(value.error || 'The account could not be disconnected.')
      await signOutAtproto()
      setState({linked:false,ready:false,pending:0}); setNotice('Your AT Protocol account is disconnected. Existing repository records remain there.')
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'The account could not be disconnected.') }
    finally { setBusy(false) }
  }

  const browserMatches = Boolean(state?.linked && atSession?.did === state.did)
  return <section className="atproto-settings" aria-labelledby="atproto-heading">
    <header><p className="eyebrow">A separate publishing identity</p><h2 id="atproto-heading">AT Protocol</h2><p>Google signs you into Open Practices. Connect an AT account to own the portable records for what you share.</p></header>
    {state?.linked && <div className="atproto-status"><span className={`status-dot ${browserMatches ? 'is-ready' : ''}`} aria-hidden="true"/><span><strong>@{state.handle}</strong><br/><code>{state.did}</code></span></div>}
    {state?.linked && !browserMatches && <p className="profile-note">This browser is not connected to the linked AT account. Connect it again to authorize publishing.</p>}
    {state?.pending ? <p role="status" className="profile-note">{state.pending} {state.pending === 1 ? 'record is' : 'records are'} waiting to publish to AT Protocol.</p> : null}
    {!browserMatches ? <form className="atproto-link-form" onSubmit={event => void connect(event)}>
      {!atSession && <label>AT Protocol handle or DID<input value={handle} onChange={event => setHandle(event.target.value)} autoComplete="username" placeholder="you.bsky.social or did:plc:…" required /></label>}
      {atSession && <p className="profile-note">Signed in to this browser as <strong>{atSession.did}</strong>. Connect this identity to your Google profile.</p>}
      <p className="profile-note">AT Protocol opens its own authorization page. Open Practices receives a DID and a permission to publish records; it never asks for an AT password.</p>
      <button type="submit" disabled={busy || (!atSession && !handle.trim())}>{busy ? 'Connecting…' : atSession ? 'Verify and connect this AT account' : 'Continue with AT Protocol'}</button>
    </form> : <div className="atproto-actions"><button type="button" disabled={busy} onClick={() => void retry()}>{busy ? 'Syncing…' : 'Publish waiting records'}</button><button type="button" disabled={busy} onClick={() => void unlink()}>Disconnect account</button></div>}
    {notice && <p role="status" className="saved-message">{notice}</p>}{error && <p role="alert" className="profile-error">{error}</p>}
  </section>
}
