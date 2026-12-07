import { ActorIdentity, type ContributorIdentity } from './PracticeEditor'
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'
import { PracticeEditor } from './PracticeEditor'
import { notifyProfileActivity } from './useProfileRevision'
import { RichDocument } from '../rich/RichContent'

export type ListingCategory = 'skill' | 'bundle'
interface Listing {
  id: string
  profileId: string
  category: ListingCategory
  name: string
  title?: string
  sourceUrl: string
  githubOwner: string
  githubRepo: string
  githubFolder: string
  author?: ContributorIdentity
  description?: string
  instructions?: string
  slug?: string
  permalink?: string
  editor?: ContributorIdentity
}
interface Example { name: string; url: string }
function artifactBody(value?: string): Record<string, unknown> | undefined {
  if (!value) return undefined
  try { return JSON.parse(value) as Record<string, unknown> } catch { return undefined }
}

export function ListingCollection({ profileId, initialCategory = 'skill', showCategoryTabs = true }: { profileId: string; initialCategory?: ListingCategory; showCategoryTabs?: boolean }) {
  const { session } = usePublicSession()
  const [category, setCategory] = useState<ListingCategory>(initialCategory)
  const [items, setItems] = useState<Listing[]>([])
  const [examples, setExamples] = useState<Record<ListingCategory, Example[]>>({ skill: [], bundle: [] })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [composing, setComposing] = useState(false)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [source, setSource] = useState('')
  const [editing, setEditing] = useState<Listing | null>(null)
  const [sharePath, setSharePath] = useState('')
  const isOwner = session?.signedIn && session.profileId === profileId

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const response = await fetch(`/api/profile/${encodeURIComponent(profileId)}/artifacts`, { headers: { Accept: 'application/json' }, cache: 'no-store' })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.error || 'Could not load listings.')
      setItems(Array.isArray(payload.items) ? (payload.items as Listing[]).filter(item => item.category === category) : [])
      if (payload.examples) setExamples(payload.examples as Record<ListingCategory, Example[]>)
      setError('')
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not load listings.') }
    finally { setLoading(false) }
  }, [profileId, category])
  useEffect(() => { void load() }, [load])
  useEffect(() => {
    if (!title.trim()) { setSharePath(''); return }
    const params = new URLSearchParams({ profileId, category, title, ...(editing ? { exclude: editing.id } : {}) })
    let active = true
    fetch(`/api/artifact-address?${params}`, { headers: { Accept: 'application/json' } })
      .then(async response => response.ok ? await response.json() as { path: string } : null)
      .then(value => { if (active && value) setSharePath(value.path) })
      .catch(() => { if (active) setSharePath('') })
    return () => { active = false }
  }, [profileId, category, title, editing])

  async function remove(id: string) {
    const response = await fetch(`/api/artifacts/${encodeURIComponent(id)}`, { method: 'DELETE', credentials: 'same-origin', headers: { Accept: 'application/json' } })
    if (!response.ok) { setError('Could not remove this listing.'); return }
    await load()
  }
  return <section className="listing-collection" aria-label="Skills and Bundles">
    <header><h2>{category === 'skill' ? 'Skills' : 'Bundles'}</h2><p>{category === 'skill' ? 'Write reusable instructions for an agent, with an optional public source repository.' : 'Share a prompt that recreates a bundle, with optional packaging and install conventions.'}</p></header>
    {showCategoryTabs && <div className="listing-tabs" role="tablist" aria-label="Listing category">
      {(['skill', 'bundle'] as const).map(value => <button key={value} type="button" role="tab" aria-selected={category === value} onClick={() => setCategory(value)}>{value === 'skill' ? 'Skills' : 'Bundles'}</button>)}
    </div>}
    {isOwner && <div className="artifact-authoring"><h3>{editing ? `Edit ${category === 'skill' ? 'Skill' : 'Bundle'}` : `New ${category === 'skill' ? 'Skill' : 'Bundle'}`}</h3>
      {!composing && !editing ? <button type="button" onClick={() => { setComposing(true); setTitle(''); setDescription(''); setSource('') }}>New {category === 'skill' ? 'Skill' : 'Bundle'}</button> : <>
      <label>Title<input required value={title} onChange={event => setTitle(event.target.value)} /></label>
      <p>Short address: {sharePath || '…'}</p>
      {category === 'skill' && <label>When should an agent use this skill?<input value={description} onChange={event => setDescription(event.target.value)} /></label>}
      <PracticeEditor key={editing?.id || 'new-artifact'} initialBody={artifactBody(editing?.instructions)} artifactCategory={category} artifactTitle={title} artifactDescription={description} artifactSource={source} artifactSourceControl={<details className="artifact-github"><summary>Link GitHub (optional)</summary><label>Public repository or folder URL<input type="url" value={source} onChange={event => setSource(event.target.value)} placeholder="https://github.com/owner/repo/tree/main/folder" /></label>{source && <p>Agents use GitHub first for the current version. Put human documentation in open-practices.md or README.md.</p>}</details>} editUrl={editing ? `/api/artifacts/${editing.id}` : undefined} onArtifactSaved={() => { setComposing(false); setEditing(null); notifyProfileActivity(); void load() }} onPublished={() => {}} />
      <button type="button" onClick={() => { setComposing(false); setEditing(null) }}>Cancel</button></>}
    </div>}
    {error && <p role="alert" className="listing-error">{error}</p>}
    {loading ? <p role="status">Loading listings…</p> : items.length ? <div className="listing-grid">{items.map(item => <article className="github-listing" key={item.id}>
      {item.author && <p className="listing-author"><ActorIdentity person={item.author} /></p>}
      {item.editor && <p className="listing-author">Edited by <ActorIdentity person={item.editor} /></p>}
      <h3>{item.title || item.name}</h3><p>{item.description}</p>{artifactBody(item.instructions) && <RichDocument body={artifactBody(item.instructions)!} />}
      {item.sourceUrl && <p className="listing-attribution">Source: <a href={item.sourceUrl} target="_blank" rel="noreferrer">{item.githubOwner}/{item.githubRepo}{item.githubFolder ? `/${item.githubFolder}` : ''}</a></p>}
      {item.id && <p><a href={`/artifacts/${item.id}`}>Open artifact</a> <button type="button" onClick={() => void navigator.clipboard.writeText(new URL(`/artifacts/${item.id}`,location.origin).href)}>Copy link</button></p>}
      {item.id && <Link className="listing-write" to={`/?about=${encodeURIComponent(item.id)}`}>Write a Practice about this</Link>}
      {isOwner && item.id && item.category === 'skill' && !item.sourceUrl && item.instructions && <p><a href={`/artifacts/${item.id}?download=1`} download="SKILL.md">Download SKILL.md</a></p>}
      {isOwner && <button type="button" onClick={() => { setEditing(item); setTitle(item.title || item.name); setDescription(item.description || ''); setSource(item.sourceUrl || ''); setComposing(true) }}>Edit</button>}
      {item.sourceUrl && <Link className="listing-write" to={`/?source=${encodeURIComponent(item.sourceUrl)}`}>Write a Practice using this</Link>}
      {isOwner && <button type="button" className="listing-remove" onClick={() => void remove(item.id)}>Remove listing</button>}
    </article>)}</div> : <div className="listing-empty"><p>{category === 'skill' ? 'No Skills yet. Add a title and instructions agents can reuse.' : 'No Bundles yet. Share the prompt and install details needed to recreate one.'}</p>
      <h3>Examples</h3><ul>{examples[category].map(example => <li key={example.url}><a href={example.url} target="_blank" rel="noreferrer">{example.name}</a></li>)}</ul>
    </div>}
  </section>
}
