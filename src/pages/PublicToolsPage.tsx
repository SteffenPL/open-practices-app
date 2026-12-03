import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import type { CatalogTool } from '../lib/catalogService'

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

export function PublicToolsPage() {
  const [tools, setTools] = useState<CatalogTool[]>([])
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let active = true
    read<{items: CatalogTool[]}>('/api/tools').then(result => {
      if (active) setTools(result.items)
    }).catch(cause => {
      if (active) setError(cause instanceof Error ? cause.message : 'Could not load tools.')
    })
    return () => { active = false }
  }, [])
  return <main className="page"><section className="card">
    <h1>Tools</h1>
    <p className="muted">Tools referenced by published practices.</p>
    {error && <p role="alert" className="timeline-error">{error}</p>}
    {!error && !tools.length && <p className="muted">Loading tools…</p>}
    <ul>{tools.map(tool => <li key={tool.id}><Link to={`/tools/${tool.id}`}>{tool.name}</Link>{tool.description && <span> — {tool.description}</span>}</li>)}</ul>
  </section></main>
}

export function PublicToolPage() {
  const { id } = useParams<{id: string}>()
  const [tool, setTool] = useState<CatalogTool | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    if (!id) return
    let active = true
    setTool(null)
    read<CatalogTool>(`/api/tools/${encodeURIComponent(id)}`).then(result => {
      if (active) setTool(result)
    }).catch(cause => {
      if (active) setError(cause instanceof Error ? cause.message : 'Could not load tool.')
    })
    return () => { active = false }
  }, [id])
  return <main className="page"><article className="card">
    <Link to="/tools">← Tools</Link>
    {error ? <p role="alert" className="timeline-error">{error}</p> : !tool ? <p className="muted">Loading tool…</p> : <>
      <h1>{tool.name}</h1>
      {tool.description && <p>{tool.description}</p>}
      <ul>{[...(tool.website_url ? [tool.website_url] : []), ...(tool.repo_url ? [tool.repo_url] : []), ...(tool.urls ?? [])].map(safeWebUrl).filter((url, index, all): url is string => Boolean(url) && all.indexOf(url) === index).map(url => <li key={url}><a href={url} target="_blank" rel="noreferrer">{url}</a></li>)}</ul>
      {tool.apm_id && <p className="muted">Package: {tool.apm_id}</p>}
      {tool.name_aliases?.length ? <p>Also known as: {tool.name_aliases.join(', ')}</p> : null}
      {tool.aliases?.length ? <p>Aliases: {tool.aliases.map(alias => <span key={alias.id}><Link to={`/tools/${alias.id}`}>{alias.name}</Link>{' '}</span>)}</p> : null}
      {tool.commands?.length ? <section><h2>Commands</h2><ul>{tool.commands.map(command => <li key={command.name}><code>{command.name}</code>{command.description ? ` — ${command.description}` : ''}</li>)}</ul></section> : null}
      {tool.install_command && <section><h2>Install</h2><pre><code>{tool.install_command}</code></pre></section>}
      {tool.install_commands && Object.entries(tool.install_commands).some(([, command]) => Boolean(command)) && <section><h2>Platform install commands</h2>{Object.entries(tool.install_commands).filter(([, command]) => Boolean(command)).map(([platform, command]) => <div key={platform}><h3>{platform}</h3><pre><code>{command}</code></pre></div>)}</section>}
    </>}
  </article></main>
}
