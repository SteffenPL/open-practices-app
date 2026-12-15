import { useCallback, useEffect, useState } from 'react'
import { Button } from '../components/ui/button'
import { useAppDataSource } from '../data/app-data-source'
import { notifyProfileActivity } from './useProfileRevision'

interface Candidate {
  key: string
  kind: 'skill' | 'bundle'
  path: string
  title: string
  description?: string
  readerDescription?: string
  sourceUrl?: string
}

interface GitConnection {
  id: string
  sourceUrl: string
  branch: string
  sha: string
  lastSync?: string
  error?: string | null
  autoPublish: boolean
  items: { key: string; kind: 'skill' | 'bundle'; path: string; title: string; artifactId: string }[]
}

export function GitSourceManager() {
  const source = useAppDataSource()
  const [connections, setConnections] = useState<GitConnection[]>([])
  const [sourceUrl, setSourceUrl] = useState('')
  const [candidates, setCandidates] = useState<Candidate[]>([])
  const [previewSha, setPreviewSha] = useState('')
  const [selected, setSelected] = useState<string[]>([])
  const [folder, setFolder] = useState('')
  const [autoPublish, setAutoPublish] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [expanded, setExpanded] = useState(false)

  const loadConnections = useCallback(async () => {
    const response = await source.request('/api/git-sources', { cache: 'no-store', headers: { Accept: 'application/json' } })
    const payload = await response.json()
    if (!response.ok) throw new Error(payload.error || 'Could not load Git connections.')
    setConnections(Array.isArray(payload.items) ? payload.items : [])
  }, [source])

  useEffect(() => { if (expanded) void loadConnections().catch(cause => setError(cause instanceof Error ? cause.message : 'Could not load Git connections.')) }, [expanded, loadConnections])

  async function preview() {
    setBusy(true); setError(''); setNotice('')
    try {
      const response = await source.request('/api/git-sources/preview', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Open-Practices': '1' }, body: JSON.stringify({ sourceUrl }) })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.error || 'Could not preview this repository.')
      const next: Candidate[] = Array.isArray(payload.items) ? payload.items : []
      setCandidates(next)
      setPreviewSha(typeof payload.sha === 'string' ? payload.sha : '')
      setSelected([])
      const warning = typeof payload.warning === 'string' ? payload.warning : Array.isArray(payload.warnings) ? payload.warnings.filter((value: unknown) => typeof value === 'string').join(' ') : ''
      setNotice(`Found ${next.length} publishable ${next.length === 1 ? 'item' : 'items'}. Choose what to publish.${warning ? ` ${warning}` : ''}`)
    } catch (cause) { setCandidates([]); setSelected([]); setError(cause instanceof Error ? cause.message : 'Could not preview this repository.') }
    finally { setBusy(false) }
  }

  async function connect() {
    const selection = candidates.filter(item => selected.includes(item.key)).map(({ key, kind, path }) => ({ key, kind, path }))
    const normalizedFolder = folder.trim().replace(/^\/+|\/+$/g, '')
    if (normalizedFolder && !selection.some(item => item.kind === 'bundle' && item.path === normalizedFolder)) {
      selection.push({ key: `bundle:${normalizedFolder}`, kind: 'bundle', path: normalizedFolder })
    }
    setBusy(true); setError(''); setNotice('')
    try {
      const response = await source.request('/api/git-sources', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Open-Practices': '1' }, body: JSON.stringify({ sourceUrl, selection, autoPublish, previewSha }) })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.error || 'Could not connect this repository.')
      setConnections(current => [...current.filter(item => item.id !== payload.id), payload])
      setCandidates([]); setSelected([]); setPreviewSha(''); setSourceUrl(''); setFolder(''); setAutoPublish(false); setNotice('Repository connected and selected publications are being added.')
      notifyProfileActivity()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not connect this repository.') }
    finally { setBusy(false) }
  }

  async function sync(id: string) {
    setBusy(true); setError(''); setNotice('')
    try {
      const response = await source.request(`/api/git-sources/${encodeURIComponent(id)}/sync`, { method: 'POST', headers: { 'X-Open-Practices': '1' } })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.error || 'Could not sync this repository.')
      setConnections(current => current.map(item => item.id === id ? payload : item))
      setNotice('Repository synced.')
      notifyProfileActivity()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not sync this repository.'); void loadConnections().catch(() => {}) }
    finally { setBusy(false) }
  }

  async function disconnect(id: string) {
    setBusy(true); setError(''); setNotice('')
    try {
      const response = await source.request(`/api/git-sources/${encodeURIComponent(id)}`, { method: 'DELETE', headers: { 'X-Open-Practices': '1' } })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.error || 'Could not disconnect this repository.')
      setConnections(current => current.filter(item => item.id !== id))
      setNotice('Repository disconnected. Published pages and discussions remain available.')
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not disconnect this repository.') }
    finally { setBusy(false) }
  }

  async function stopSyncing(connectionId: string, artifactId: string) {
    setBusy(true); setError(''); setNotice('')
    try {
      const response = await source.request(`/api/git-sources/${encodeURIComponent(connectionId)}/items/${encodeURIComponent(artifactId)}`, { method: 'DELETE', headers: { 'X-Open-Practices': '1' } })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.error || 'Could not stop syncing this publication.')
      setConnections(current => current.map(item => item.id === connectionId ? payload : item))
      setNotice('Publication is no longer managed by GitHub. Its artifact and discussion remain available.')
      notifyProfileActivity()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not stop syncing this publication.') }
    finally { setBusy(false) }
  }

  return <section className="git-source-manager" aria-labelledby="git-source-heading">
    {!expanded && <Button type="button" variant="outline" onClick={() => setExpanded(true)}>Manage Skills and Bundles from GitHub</Button>}
    {expanded && <>
    <header><div><h2 id="git-source-heading">Manage from GitHub</h2><p>Connect a repository you maintain to publish and update Skills or Bundles from Git.</p></div></header>
    {connections.map(connection => <article className="git-source-connection" key={connection.id}>
      <div><a href={connection.sourceUrl} target="_blank" rel="noreferrer">{connection.sourceUrl.replace(/^https:\/\/github\.com\//, '')}</a><p>{connection.items.length} published · {connection.branch} · {connection.sha.slice(0, 7)}{connection.lastSync ? ` · synced ${new Date(connection.lastSync).toLocaleString()}` : ''}</p>
        <ul className="git-source-published">{connection.items.map(item => <li key={item.key}><a href={`#/artifacts/${encodeURIComponent(item.artifactId)}`}>{item.title}</a> · {item.kind}<Button type="button" size="xs" variant="ghost" disabled={busy || connection.items.length <= 1} title={connection.items.length <= 1 ? 'Disconnect the repository to stop its only publication' : 'Stop syncing this publication'} onClick={() => void stopSyncing(connection.id, item.artifactId)}>Stop syncing</Button></li>)}</ul>
        {connection.error && <p role="alert">Sync failed. {connection.error}</p>}</div>
      <div className="git-source-actions"><Button type="button" variant="outline" disabled={busy} onClick={() => void sync(connection.id)}>Sync now</Button><Button type="button" variant="ghost" disabled={busy} onClick={() => void disconnect(connection.id)}>Disconnect</Button></div>
    </article>)}
    <form className="git-source-form" onSubmit={event => { event.preventDefault(); void preview() }}>
      <label htmlFor="git-source-url">Public GitHub repository or folder URL</label>
      <div className="git-source-url-row"><input id="git-source-url" type="url" placeholder="https://github.com/you/your-skills" value={sourceUrl} disabled={busy} onChange={event => { setSourceUrl(event.target.value); setCandidates([]); setSelected([]); setPreviewSha(''); setFolder(''); setAutoPublish(false); setNotice(''); setError('') }} required /><Button type="submit" variant="outline" disabled={busy}>{busy ? 'Working…' : 'Preview'}</Button></div>
    </form>
    {candidates.length > 0 && <div className="git-source-preview">
      <h3>Choose what to publish</h3>
      <p>Skills and Bundles can share a repository. Bundle files can follow any layout, including APM manifests.</p>
      {candidates.map(item => <label key={item.key} className="git-source-choice"><input type="checkbox" checked={selected.includes(item.key)} onChange={event => setSelected(current => event.target.checked ? [...current, item.key] : current.filter(key => key !== item.key))} /><span><strong>{item.title}</strong><small>{item.kind === 'skill' ? 'Skill' : 'Bundle'} · {item.path || 'repository root'}</small></span></label>)}
      <label className="git-source-folder" htmlFor="git-bundle-folder">Add a Bundle from another folder (optional)<input id="git-bundle-folder" placeholder="e.g. tools/my-setup" value={folder} onChange={event => setFolder(event.target.value)} /></label>
      <label className="git-source-auto"><input type="checkbox" checked={autoPublish} onChange={event => setAutoPublish(event.target.checked)} />Automatically publish new entries from an Open Practices manifest</label>
      <Button type="button" disabled={busy || (selected.length === 0 && !folder.trim())} onClick={() => void connect()}>Connect repository</Button>
    </div>}
    {notice && <p role="status">{notice}</p>}{error && <p role="alert">{error}</p>}
    <Button type="button" variant="ghost" onClick={() => { setExpanded(false); setCandidates([]); setSelected([]); setPreviewSha('') }}>Close Git manager</Button>
    </>}
  </section>
}
