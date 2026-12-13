import { type ContributorIdentity } from './PracticeEditor'
import { useEffect, useState } from 'react'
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
  questions?: PracticeItem[]
  replies: ReplyItem[]
  listings: ListingResult[]
}

export function SearchPage() {
  const dataSource = useAppDataSource()
  const [searchParams] = useSearchParams()
  const url = searchParams.get('url') || ''
  const query = searchParams.get('q') || ''
  const [results, setResults] = useState<SearchResults | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const matchedQuestions = results?.questions ?? results?.practices.filter(item => item.kind === 'question') ?? []
  const matchedPractices = results?.practices.filter(item => item.kind !== 'question') ?? []

  useEffect(() => {
    if (!url && !query) { setResults(null); setError(''); return }
    let active = true
    setLoading(true)
    setError('')
    const params = new URLSearchParams(url ? { url } : { q: query })
    dataSource.request(`/api/search?${params}`, { headers: { Accept: 'application/json' } })
      .then(async response => {
        const payload = await response.json()
        if (!response.ok) throw new Error(payload.error || 'Search could not be completed.')
        if (active) setResults(payload as SearchResults)
      })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Search could not be completed.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [url, query, dataSource])

  return <main className="timeline-page"><div className="timeline-shell search-page">
    <header className="feed-heading"><h1>{query || url ? `Search results for “${query || url}”` : 'Search'}</h1></header>
    {query && <p className="search-result-limit">Matching Practices, Questions, Skills, and Bundles are ranked by relevance. Search text is sent to LunaRoute to find related community posts.</p>}
    {loading && <p role="status" className="timeline-empty">Searching…</p>}
    {error && <p role="alert" className="timeline-error">{error}</p>}
    {results && !loading && <>
      <section className="search-results" aria-labelledby="practice-results-title">
        <h2 id="practice-results-title">Practices</h2>
        {matchedPractices.length ? matchedPractices.map(item => <PracticeCard key={item.id} item={item} />) : <p className="search-empty">No matching Practices.</p>}
      </section>
      <section className="search-results" aria-labelledby="question-results-title">
        <h2 id="question-results-title">Questions</h2>
        {matchedQuestions.length ? matchedQuestions.map(item => <PracticeCard key={item.id} item={item} />) : <p className="search-empty">No matching Questions.</p>}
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
