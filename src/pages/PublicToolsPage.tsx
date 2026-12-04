import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams, useParams } from 'react-router-dom'
import type { CatalogTool } from '../lib/catalogService'
import { InstallOSPicker } from '../components/InstallOSPicker'
import { CopyCommandButton } from '../components/PracticeCommands'
import { toolInstallCommand, useInstallOS } from '../lib/installCommands'
import './tool-catalog.css'

function safeWebUrl(value: string): string | null {
  try {
    const url = new URL(value)
    return url.protocol === 'https:' || url.protocol === 'http:' ? url.toString() : null
  } catch {
    return null
  }
}

async function read<T>(path: string): Promise<T> {
  const response = await fetch(path, { headers: { Accept: 'application/json' } })
  if (!response.ok) throw new Error(response.status === 404 ? 'Tool not found.' : `Could not load tools (${response.status}).`)
  return response.json() as Promise<T>
}

function Frame({ children }: { children: React.ReactNode }) {
  return <main className="page tool-page"><section className="tool-sheet">{children}</section></main>
}

function searchableText(tool: CatalogTool): string {
  return [
    tool.name, tool.description, tool.apm_id, tool.repo_url, tool.website_url,
    ...(tool.urls ?? []), ...(tool.name_aliases ?? []),
    ...(tool.commands ?? []).flatMap(command => [command.name, command.description]),
    ...Object.values(tool.install_commands ?? {}), tool.install_command,
  ].filter(Boolean).join(' ').toLocaleLowerCase()
}

export function PublicToolsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const query = searchParams.get('q') ?? ''
  const [rows, setRows] = useState<CatalogTool[] | null>(null)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    let active = true
    setRows(null)
    setError('')
    read<{ items: CatalogTool[] } | CatalogTool[]>('/api/tools').then(result => {
      if (active) setRows(Array.isArray(result) ? result : result.items)
    }).catch(cause => {
      if (active) setError(cause instanceof Error ? cause.message : 'Could not load the catalog.')
    })
    return () => { active = false }
  }, [retry])
  const filteredRows = useMemo(() => {
    const term = query.trim().toLocaleLowerCase().replace(/^#/, '')
    return (rows ?? []).filter(tool => !term || searchableText(tool).includes(term))
  }, [rows, query])

  return <Frame><Link className="tool-back" to="/">← Practices</Link>
    <div className="tool-heading">
      <h1>Tool catalog</h1>
      <Link className="primary-as-link" to="/tools/new">New tool</Link>
    </div>
    <label className="tool-search tool-catalog-search"><span>Search the catalog</span><input type="search" value={query} placeholder="Name or package identifier" onChange={event => setSearchParams(previous => {
      const next = new URLSearchParams(previous)
      if (event.target.value) next.set('q', event.target.value)
      else next.delete('q')
      return next
    }, { replace: true })} /></label>
    {error ? <p role="alert">{error} <button type="button" onClick={() => setRetry(value => value + 1)}>Retry</button></p>
      : rows === null ? <p role="status">Loading tools…</p>
      : filteredRows.length ? <div className="tool-list">{filteredRows.map(tool => <Link key={tool.id} to={`/tools/${tool.id}`} className="tool-row">
        <strong>{tool.name}</strong>
        {tool.description && <p>{tool.description}</p>}
        {(tool.apm_id || tool.repo_url || tool.website_url) && <small>{tool.apm_id || tool.repo_url || tool.website_url}</small>}
      </Link>)}</div>
      : <p>No matching tools.</p>}
  </Frame>
}

export function PublicToolPage() {
  const { id = '' } = useParams()
  const [tool, setTool] = useState<CatalogTool | null>(null)
  const [error, setError] = useState('')
  const [os] = useInstallOS()
  useEffect(() => {
    let active = true
    setTool(null)
    setError('')
    read<CatalogTool>(`/api/tools/${encodeURIComponent(id)}`).then(result => {
      if (active) setTool(result)
    }).catch(cause => {
      if (active) setError(cause instanceof Error ? cause.message : 'Could not load tool.')
    })
    return () => { active = false }
  }, [id])
  const command = tool ? toolInstallCommand(tool, os) : ''

  return <Frame><Link className="tool-back" to="/tools">← Tool catalog</Link>
    {error ? <p role="alert">{error}</p> : !tool ? <p role="status">Loading tool…</p> : <>
      <div className="tool-heading"><h1>{tool.name}</h1></div>
      {tool.merged_into && <p>This entry was merged. <Link to={`/tools/${encodeURIComponent(tool.merged_into)}`}>Open the surviving tool</Link></p>}
      {tool.description && <p className="tool-intro">{tool.description}</p>}
      {tool.apm_id && <p className="tool-package-id"><code>{tool.apm_id}</code></p>}
      {tool.name_aliases?.length ? <p>Also known as {tool.name_aliases.join(', ')}</p> : null}
      <div className="tool-actions">{[...new Set([
        ...(tool.urls ?? []), tool.website_url ?? '', tool.repo_url ?? '',
      ].map(safeWebUrl).filter((url): url is string => Boolean(url)))].map((url, index) => <a key={url} aria-label={(index === 0 ? 'Primary link: ' : '') + url} href={url} target="_blank" rel="noreferrer">{url.replace(/^https?:\/\//i, '').replace(/\/$/, '')} ↗</a>)}</div>
      {(tool.install_command || Object.values(tool.install_commands ?? {}).some(Boolean)) && <section className="tool-section"><h2>Install command</h2><InstallOSPicker />{command ? <div className="tool-install"><pre><code>{command}</code></pre><CopyCommandButton text={command} label="Copy install command" /></div> : <p className="muted">No command listed for this platform.</p>}</section>}
      {tool.commands?.length ? <details className="tool-section"><summary>Commands ({tool.commands.length})</summary><dl>{tool.commands.map(item => <div key={item.name}><dt><code>{item.name}</code></dt>{item.description && <dd>{item.description}</dd>}</div>)}</dl></details> : null}
      {tool.aliases?.length ? <section className="tool-section"><h2>Aliases</h2><div className="tool-list">{tool.aliases.map(alias => <Link className="tool-row" key={alias.id} to={`/tools/${encodeURIComponent(alias.id)}`}><strong>{alias.name}</strong>{alias.apm_id && <small>{alias.apm_id}</small>}</Link>)}</div></section> : null}
    </>}
  </Frame>
}
