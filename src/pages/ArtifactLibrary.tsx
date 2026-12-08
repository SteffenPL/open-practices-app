import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'
import { useAppDataSource } from '../data/app-data-source'
import { PracticeBody, PracticeEditor, ReactionActions } from './PracticeEditor'
import type { PracticeItem } from './PracticeEditor'
import './artifact-library.css'

type Artifact = {
  id: string; profileId: string; category: 'skill' | 'bundle'; title: string
  description: string; instructions: string; sourceUrl: string | null; githubRef?: string
  createdAt?: string; displayName: string; pictureUrl?: string | null
  like_count?: number; liked_by_me?: boolean; use_count?: number; used_by_me?: boolean
}

function ArtifactComposer({ category, onSaved }: { category: 'skill' | 'bundle'; onSaved: () => void }) {
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [source, setSource] = useState('')
  const [open, setOpen] = useState(false)
  return <section className="artifact-composer">
    {!open ? <button className="button-primary" type="button" onClick={() => setOpen(true)}>Share a {category}</button> : <>
      <div className="artifact-fields">
        <label>Title<input value={title} maxLength={160} onChange={event => setTitle(event.target.value)} placeholder={category === 'skill' ? 'Review a pull request' : 'A thoughtful research setup'} /></label>
        {category === 'skill' && <label>When should someone use this?<textarea rows={2} maxLength={1000} value={description} onChange={event => setDescription(event.target.value)} placeholder="A short description that helps people and agents choose this skill." /></label>}
        <label>Public GitHub repository or folder <span className="field-optional">optional</span><input type="url" value={source} onChange={event => setSource(event.target.value)} placeholder="https://github.com/you/repo/tree/main/skill" /></label>
      </div>
      <PracticeEditor artifactCategory={category} artifactTitle={title} artifactDescription={description} artifactSource={source} onPublished={() => {}} onArtifactSaved={() => { onSaved(); setOpen(false); setTitle(''); setDescription(''); setSource('') }} artifactSourceControl={<p className="source-note">When a repository is linked, Open Practices displays its README, then AGENTS.md, then SKILL.md when available. The source stays linked to its version.</p>} />
      <button type="button" className="quiet-button" onClick={() => setOpen(false)}>Cancel</button>
    </>}
  </section>
}

export function ArtifactLibrary({ category }: { category: 'skill' | 'bundle' }) {
  const dataSource = useAppDataSource()
  const { session } = usePublicSession()
  const location = useLocation()
  const [items, setItems] = useState<Artifact[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  useEffect(() => {
    let active = true
    setLoading(true); setError('')
    dataSource.request(`/api/${category === 'skill' ? 'skills' : 'bundles'}`, { headers: { Accept: 'application/json' } })
      .then(async response => { const payload = await response.json(); if (!response.ok) throw new Error(payload.error || 'This collection could not be loaded.'); if (active) setItems(Array.isArray(payload.items) ? payload.items : []) })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'This collection could not be loaded.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [category, dataSource, refreshKey])
  const title = category === 'skill' ? 'Skills' : 'Bundles'
  return <main className="library-page page-wrap">
    <header className="page-intro"><p className="eyebrow">Made to be passed along</p><h1>{category === 'skill' ? 'Skills for the work in front of you.' : 'Bundles that bring useful things together.'}</h1><p>{category === 'skill' ? 'Small, focused instructions for a moment when an AI agent can help.' : 'Prompts and collections that help an agent recreate a useful setup.'}</p></header>
    {session?.signedIn && <ArtifactComposer key={category} category={category} onSaved={() => setRefreshKey(value => value + 1)} />}
    {!session?.signedIn && <p className="signin-note"><a href={`/auth/google/start${location.pathname.endsWith('skills') ? '?from=skills' : '?from=bundles'}`}>Sign in</a> to share a {category}.</p>}
    <section className="library-list" aria-label={title}>
      {loading && <p role="status" className="quiet-state">Finding shared {title.toLowerCase()}…</p>}
      {error && <p role="alert" className="error-state">{error} <button type="button" onClick={() => setRefreshKey(value => value + 1)}>Try again</button></p>}
      {!loading && !error && items.length === 0 && <div className="quiet-state empty-state"><p>No {title.toLowerCase()} have been shared yet.</p><p>A clear title and one useful detail is a good place to begin.</p></div>}
      {items.map(item => <article className="library-card" key={item.id}>
        <div className="card-byline"><span className="avatar-small" aria-hidden="true">{item.pictureUrl ? <img src={item.pictureUrl} alt="" /> : item.displayName.slice(0, 1).toUpperCase()}</span><span>{item.displayName}</span><span className="dot">·</span><span>{category}</span></div>
        <h2><Link to={`/artifacts/${item.id}`}>{item.title}</Link></h2>
        {category === 'skill' ? <p className="card-description">{item.description}</p> : item.instructions && <div className="bundle-excerpt"><PracticeBody body={parseBody(item.instructions)} /></div>}
        {item.sourceUrl && <a className="source-link" href={item.sourceUrl} target="_blank" rel="noreferrer">View source ↗{item.githubRef ? ` · ${item.githubRef}` : ''}</a>}
        <footer><ReactionActions target="artifacts" id={item.id} likeCount={item.like_count ?? 0} liked={item.liked_by_me ?? false} useCount={item.use_count} used={item.used_by_me} /><Link className="read-link" to={`/artifacts/${item.id}`}>Read {category} <span aria-hidden="true">→</span></Link></footer>
      </article>)}
    </section>
  </main>
}

export function ArtifactPage() {
  const { pathname } = useLocation()
  const id = pathname.split('/').at(-1) || ''
  const dataSource = useAppDataSource()
  const [item, setItem] = useState<Artifact | null>(null)
  const [docs, setDocs] = useState<{ name: string; content: string; sourceUrl: string | null }[]>([])
  const [sourceError, setSourceError] = useState('')
  const [state, setState] = useState<'loading' | 'ready' | 'missing' | 'error'>('loading')
  useEffect(() => {
    let active = true
    setState('loading')
    dataSource.request(`/api/artifacts/${encodeURIComponent(id)}`, { headers: { Accept: 'application/json' } })
      .then(async response => { const payload = await response.json(); if (response.status === 404) { if (active) setState('missing'); return } if (!response.ok || !payload.item) throw new Error('The shared item could not be loaded.'); if (active) { setItem(payload.item); setState(payload.item.removed ? 'missing' : 'ready') } })
      .catch(() => { if (active) setState('error') })
    return () => { active = false }
  }, [dataSource, id])
  useEffect(() => {
    if (!item?.sourceUrl) return
    let active = true
    dataSource.request(`/api/artifacts/${encodeURIComponent(id)}/source`, { headers: { Accept: 'application/json' } })
      .then(async response => { const payload = await response.json(); if (!response.ok) throw new Error(payload.error || 'Source documentation could not be loaded.'); if (active) { setDocs(payload.documents || []); if (payload.inaccessible) setSourceError('Some source files could not be retrieved. The repository link is still available.') } })
      .catch(() => { if (active) setSourceError('The repository is unavailable right now. Its source link is still available.') })
    return () => { active = false }
  }, [dataSource, id, item?.sourceUrl])
  return <main className="artifact-detail page-wrap">
    <Link to={item?.category === 'bundle' ? '/bundles' : '/skills'} className="back-link">← {item?.category === 'bundle' ? 'Bundles' : 'Skills'}</Link>
    {state === 'loading' && <p role="status" className="quiet-state">Opening this {item?.category || 'shared item'}…</p>}
    {state === 'error' && <p role="alert" className="error-state">This shared item could not be loaded. <button type="button" onClick={() => window.location.reload()}>Try again</button></p>}
    {state === 'missing' && <section className="quiet-state"><h1>This item is no longer available.</h1><p>It may have been removed by its author.</p></section>}
    {state === 'ready' && item && <article>
      <p className="eyebrow">{item.category === 'skill' ? 'Skill' : 'Bundle'} · shared by {item.displayName}</p>
      <h1>{item.title}</h1>
      {item.category === 'skill' && <p className="when-to-use">{item.description}</p>}
      {item.instructions && <section className="artifact-instructions" aria-label={item.category === 'skill' ? 'Skill instructions' : 'Bundle prompt'}><h2>{item.category === 'skill' ? 'How to use it' : 'Prompt'}</h2><PracticeBody body={parseBody(item.instructions)} /></section>}
      {item.sourceUrl && <section className="upstream-source"><h2>From the repository</h2><p><a href={item.sourceUrl} target="_blank" rel="noreferrer">Open the GitHub source ↗</a>{item.githubRef && <span> · version <code>{item.githubRef}</code></span>}</p>{sourceError && <p role="status">{sourceError}</p>}{docs.map(doc => <details className="source-document" key={doc.name} open={doc.name === 'README.md'}><summary>{doc.name}{doc.sourceUrl && <a href={doc.sourceUrl} target="_blank" rel="noreferrer" onClick={event => event.stopPropagation()}>Source ↗</a>}</summary><pre>{doc.content}</pre></details>)}{!sourceError && docs.length === 0 && <p className="quiet-state">No README.md, AGENTS.md or SKILL.md was found at this source.</p>}</section>}
      <footer className="artifact-actions"><ReactionActions target="artifacts" id={item.id} likeCount={item.like_count ?? 0} liked={item.liked_by_me ?? false} useCount={item.use_count} used={item.used_by_me} /></footer>
    </article>}
  </main>
}

function parseBody(value: string): Record<string, unknown> | null {
  try { const parsed = JSON.parse(value) as Record<string, unknown>; return parsed.root ? parsed : null } catch { return null }
}

export type { PracticeItem }
