import { type ContributorIdentity } from './PracticeEditor'
import { useEffect, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ArtifactCard, PracticeCard, type ArtifactCardItem, type PracticeItem, type ReplyItem } from './PracticeEditor'
import { CommentCard } from './PracticePage'
import './search.css'
import { useAppDataSource } from '../data/app-data-source'

interface ListingResult {
  id: string
  profileId: string
  profileName: string
  category: 'skill' | 'bundle'
  name: string
  sourceUrl: string
  githubFolder: string
  author?: ContributorIdentity
  description?: string
  instructions?: string
  permalink?: string
  githubOwner?: string
  githubRepo?: string
  like_count?: number
  liked_by_me?: boolean
  use_count?: number
  used_by_me?: boolean
  comment_count?: number
}
interface SearchResults {
  practices: PracticeItem[]
  replies: ReplyItem[]
  listings: ListingResult[]
}

export function SearchPage() {
  const dataSource = useAppDataSource()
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
    dataSource.request(`/api/search?${new URLSearchParams({ url })}`, { headers: { Accept: 'application/json' } })
      .then(async response => {
        const payload = await response.json()
        if (!response.ok) throw new Error(payload.error || 'Search could not be completed.')
        if (active) setResults(payload as SearchResults)
      })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Search could not be completed.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [url, dataSource])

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
      <p>Searches published Practices, comments, and Skills or Bundles that reference this destination.</p>
    </form>
    {loading && <p role="status" className="timeline-empty">Searching…</p>}
    {error && <p role="alert" className="timeline-error">{error}</p>}
    {results && !loading && <>
      <section className="search-results" aria-labelledby="practice-results-title">
        <h2 id="practice-results-title">Practices</h2>
        {results.practices.length ? results.practices.map(item => <PracticeCard key={item.id} item={item} />) : <p className="search-empty">No matching Practices.</p>}
      </section>
      <section className="search-results" aria-labelledby="reply-results-title">
        <h2 id="reply-results-title">Comments</h2>
        {results.replies.length ? results.replies.map(reply => <CommentCard key={reply.id} comment={reply} articleId={reply.artifact_id || reply.practice_id || ''} artifact={Boolean(reply.artifact_id || !reply.practice_id)} />) : <p className="search-empty">No matching comments.</p>}
      </section>
      <section className="search-results" aria-labelledby="listing-results-title">
        <h2 id="listing-results-title">Skills and Bundles</h2>
        {results.listings.length ? results.listings.map(listing => <ArtifactCard key={listing.id} artifact={{ ...listing, title: listing.name, author: listing.author || { id: listing.profileId, display_name: listing.profileName }, permalink: listing.permalink || `/artifacts/${listing.id}` } satisfies ArtifactCardItem} />) : <p className="search-empty">No matching Skills or Bundles.</p>}
      </section>
    </>}
  </div></main>
}
