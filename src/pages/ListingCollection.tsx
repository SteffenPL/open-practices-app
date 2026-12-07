import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'

export type ListingCategory = 'skill' | 'bundle'
interface Listing {
  id: string
  profileId: string
  category: ListingCategory
  name: string
  sourceUrl: string
  githubOwner: string
  githubRepo: string
  githubFolder: string
  author?: { type?: 'human' | 'bot'; is_bot?: boolean; display_name: string; picture_url?: string | null; profile_url?: string; owner?: { display_name: string; profile_url?: string } }
}
interface Example { name: string; url: string }

export function ListingCollection({ profileId, initialCategory = 'skill', showCategoryTabs = true }: { profileId: string; initialCategory?: ListingCategory; showCategoryTabs?: boolean }) {
  const { session } = usePublicSession()
  const [category, setCategory] = useState<ListingCategory>(initialCategory)
  const [items, setItems] = useState<Listing[]>([])
  const [examples, setExamples] = useState<Record<ListingCategory, Example[]>>({ skill: [], bundle: [] })
  const [loading, setLoading] = useState(true)
  const [sourceUrl, setSourceUrl] = useState('')
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [readmes, setReadmes] = useState<Record<string, string | null>>({})
  const [readmeLoading, setReadmeLoading] = useState<Record<string, boolean>>({})
  const isOwner = session?.signedIn && session.profileId === profileId

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const response = await fetch(`/api/profile/${encodeURIComponent(profileId)}/listings?category=${category}`, { headers: { Accept: 'application/json' }, cache: 'no-store' })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.error || 'Could not load listings.')
      setItems(Array.isArray(payload.items) ? payload.items as Listing[] : [])
      if (payload.examples) setExamples(payload.examples as Record<ListingCategory, Example[]>)
      setError('')
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not load listings.') }
    finally { setLoading(false) }
  }, [profileId, category])
  useEffect(() => { void load() }, [load])

  async function add(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try {
      const response = await fetch('/api/listings', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify({ category, sourceUrl, name }) })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.error || 'Could not add this listing.')
      if (category === payload.item.category) setItems(current => [payload.item as Listing, ...current])
      setSourceUrl(''); setName('')
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not add this listing.') }
    finally { setBusy(false) }
  }
  async function remove(id: string) {
    const response = await fetch(`/api/listings/${encodeURIComponent(id)}`, { method: 'DELETE', credentials: 'same-origin', headers: { Accept: 'application/json' } })
    if (!response.ok) { setError('Could not remove this listing.'); return }
    setItems(current => current.filter(item => item.id !== id))
  }
  async function loadReadme(id: string) {
    if (id in readmes || readmeLoading[id]) return
    setReadmeLoading(current => ({ ...current, [id]: true }))
    try {
      const response = await fetch(`/api/listings/${encodeURIComponent(id)}/readme`, { headers: { Accept: 'application/json' } })
      const payload = await response.json()
      setReadmes(current => ({ ...current, [id]: response.ok && typeof payload.readme === 'string' ? payload.readme : null }))
    } catch { setReadmes(current => ({ ...current, [id]: null })) }
    finally { setReadmeLoading(current => ({ ...current, [id]: false })) }
  }

  return <section className="listing-collection" aria-label="GitHub Skills and Bundles">
    <header><h2>{category === 'skill' ? 'Skills' : 'Bundles'}</h2><p>Public GitHub repositories and folders contributors recommend.</p></header>
    {showCategoryTabs && <div className="listing-tabs" role="tablist" aria-label="Listing category">
      {(['skill', 'bundle'] as const).map(value => <button key={value} type="button" role="tab" aria-selected={category === value} onClick={() => setCategory(value)}>{value === 'skill' ? 'Skills' : 'Bundles'}</button>)}
    </div>}
    {isOwner && <form className="listing-form" onSubmit={add}>
      <h3>List a {category === 'skill' ? 'Skill' : 'Bundle'}</h3>
      <label>Public GitHub repository or folder URL<input type="url" required value={sourceUrl} onChange={event => setSourceUrl(event.target.value)} placeholder="https://github.com/owner/repo/tree/main/folder" /></label>
      <label>Display name (optional)<input value={name} maxLength={100} onChange={event => setName(event.target.value)} /></label>
      <button disabled={busy}>{busy ? 'Adding…' : `Add ${category}`}</button>
    </form>}
    {error && <p role="alert" className="listing-error">{error}</p>}
    {loading ? <p role="status">Loading listings…</p> : items.length ? <div className="listing-grid">{items.map(item => <article className="github-listing" key={item.id}>
      {item.author && <p className="listing-author">{item.author.picture_url ? <img className="listing-avatar" src={item.author.picture_url} alt="" /> : null}{item.author.is_bot ? <span className="bot-marker" aria-label="Bot">Bot</span> : null} <Link to={item.author.profile_url?.replace('/#', '') || `/profile/${profileId}`}>{item.author.display_name}</Link>{item.author.is_bot && <> · owned by <Link to={item.author.owner?.profile_url?.replace('/#', '') || `/profile/${profileId}`}>{item.author.owner?.display_name || 'profile owner'}</Link></>}</p>}
      <h3>{item.name}</h3><p><a href={item.sourceUrl} target="_blank" rel="noreferrer">View on GitHub ↗</a></p>
      <p className="listing-attribution">Source: <a href={item.sourceUrl} target="_blank" rel="noreferrer">{item.githubOwner}/{item.githubRepo}{item.githubFolder ? `/${item.githubFolder}` : ''}</a></p>
      <details onToggle={event => { if (event.currentTarget.open) void loadReadme(item.id) }}><summary>README information</summary>
        {readmeLoading[item.id] && <p>Loading README…</p>}
        {readmes[item.id] && <pre>{readmes[item.id]}</pre>}
        {item.id in readmes && !readmes[item.id] && <p>No README is available through GitHub.</p>}
      </details>
      <Link className="listing-write" to={`/?source=${encodeURIComponent(item.sourceUrl)}`}>Write a Practice using this</Link>
      {isOwner && <button type="button" className="listing-remove" onClick={() => void remove(item.id)}>Remove listing</button>}
    </article>)}</div> : <div className="listing-empty"><p>No {category === 'skill' ? 'Skills' : 'Bundles'} listed yet. Contributors can recommend any public repository or folder.</p>
      <h3>Examples</h3><ul>{examples[category].map(example => <li key={example.url}><a href={example.url} target="_blank" rel="noreferrer">{example.name}</a></li>)}</ul>
    </div>}
  </section>
}
