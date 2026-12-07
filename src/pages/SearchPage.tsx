import { useEffect, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Attribution, PracticeBody, type PracticeItem, type ReplyItem } from './PracticeEditor'
import './search.css'

interface ListingResult {
  id: string
  profileId: string
  profileName: string
  category: 'skill' | 'bundle'
  name: string
  sourceUrl: string
  githubFolder: string
  author?: { id: string; type?: 'human' | 'bot'; is_bot?: boolean; display_name: string; picture_url?: string | null; profile_url?: string; owner?: { display_name: string; profile_url?: string } }
}
interface SearchResults {
  practices: PracticeItem[]
  replies: ReplyItem[]
  listings: ListingResult[]
}

export function SearchPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const url = searchParams.get('url') || ''
  const [input, setInput] = useState(url)
  const [results, setResults] = useState<SearchResults | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setInput(url)
    if (!url) { setResults(null); setError(''); return }
    let active = true
    setLoading(true)
    setError('')
    fetch(`/api/search?${new URLSearchParams({ url })}`, { headers: { Accept: 'application/json' } })
      .then(async response => {
        const payload = await response.json()
        if (!response.ok) throw new Error(payload.error || 'Search could not be completed.')
        if (active) setResults(payload as SearchResults)
      })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Search could not be completed.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [url])

  function submit(event: FormEvent) {
    event.preventDefault()
    const value = input.trim()
    setSearchParams(value ? { url: value } : {})
  }

  return <main className="timeline-page"><div className="timeline-shell search-page">
    <header className="feed-heading"><h1>Search by URL</h1></header>
    <form className="destination-search" onSubmit={submit}>
      <label htmlFor="destination-url">Tool, repository, or folder URL</label>
      <div><input id="destination-url" type="url" required value={input} onChange={event => setInput(event.target.value)} placeholder="https://github.com/owner/repo/tree/main/folder" /><button type="submit">Search</button></div>
      <p>Searches published Practices, replies, and Skills or Bundles that reference this destination.</p>
    </form>
    {loading && <p role="status" className="timeline-empty">Searching…</p>}
    {error && <p role="alert" className="timeline-error">{error}</p>}
    {results && !loading && <>
      <section className="search-results" aria-labelledby="practice-results-title">
        <h2 id="practice-results-title">Practices</h2>
        {results.practices.length ? results.practices.map(item => <article className="search-result" key={item.id}>
          <Attribution author={item.author} editor={item.editor} publishedAt={item.published_at} />
          {item.deleted ? <p>Practice deleted</p> : <PracticeBody body={item.body} />}
          <Link to={`/practices/${item.id}`}>Open Practice</Link>
        </article>) : <p className="search-empty">No matching Practices.</p>}
      </section>
      <section className="search-results" aria-labelledby="reply-results-title">
        <h2 id="reply-results-title">Replies</h2>
        {results.replies.length ? results.replies.map(reply => <article className="search-result" key={reply.id}>
          <Attribution author={reply.author} editor={reply.editor} publishedAt={reply.published_at} />
          {reply.deleted ? <p>Reply deleted</p> : <PracticeBody body={reply.body} />}
          <Link to={`/practices/${reply.practice_id}?reply=${encodeURIComponent(reply.id)}`}>Open this reply</Link>
        </article>) : <p className="search-empty">No matching replies.</p>}
      </section>
      <section className="search-results" aria-labelledby="listing-results-title">
        <h2 id="listing-results-title">Skills and Bundles</h2>
        {results.listings.length ? results.listings.map(listing => <article className="search-result listing-search-result" key={listing.id}>
          <div><strong>{listing.name}</strong><span>{listing.category === 'skill' ? 'Skill' : 'Bundle'} · listed by {listing.author?.display_name || listing.profileName}{listing.author?.is_bot ? ` (bot owned by ${listing.author.owner?.display_name || listing.profileName})` : ''}</span></div>
          <a href={listing.sourceUrl} target="_blank" rel="noreferrer">Open {listing.githubFolder || 'repository'} on GitHub ↗</a>
          <Link to={`/profile/${encodeURIComponent(listing.profileId)}`}>View contributor profile</Link>
        </article>) : <p className="search-empty">No matching Skills or Bundles.</p>}
      </section>
    </>}
  </div></main>
}
