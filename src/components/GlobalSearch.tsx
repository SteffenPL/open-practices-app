import { documentSummary } from '../rich/documentSummary'
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import { useAppDataSource } from '../data/app-data-source'
import type { PracticeItem, ReplyItem, ArtifactCardItem } from '../pages/PracticeEditor'

export interface SearchMatches {
  practices: PracticeItem[]
  replies: ReplyItem[]
  listings: Array<ArtifactCardItem & { profileName?: string; name?: string }>
}

interface SearchResultsPayload {
  practices?: SearchMatches['practices']
  replies?: SearchMatches['replies']
  listings?: SearchMatches['listings']
}

const emptyMatches: SearchMatches = { practices: [], replies: [], listings: [] }

function resultHref(value: string | undefined, fallback: string, preview: boolean) {
  if (!value) return fallback
  if (value.startsWith('/#/')) return value
  if (value.startsWith('/practices/')) return `/#${value}`
  if (value.startsWith('/artifacts/') && preview) return `/#${value}`
  return value
}

function SearchSection({ title, children }: { title: string; children: ReactNode }) {
  return <section className="global-search-section" aria-label={title}>
    <div className="global-search-section-heading"><h2>{title}</h2></div>
    {children}
  </section>
}

export function GlobalSearch({ initialQuery = '', variant = 'compact' }: { initialQuery?: string; variant?: 'compact' | 'home' }) {
  const dataSource = useAppDataSource()
  const preview = dataSource.mode === 'preview'
  const [query, setQuery] = useState(initialQuery)
  const [matches, setMatches] = useState<SearchMatches>(emptyMatches)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [open, setOpen] = useState(false)
  const [searchFocused, setSearchFocused] = useState(false)
  const [activeIndex, setActiveIndex] = useState(-1)
  const containerRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const requestVersion = useRef(0)
  const trimmedQuery = query.trim()
  const canSearch = trimmedQuery.length >= 2 || /^https?:\/\//i.test(trimmedQuery)
  const searchUrl = /^https?:\/\//i.test(trimmedQuery)
    ? `/#/search?url=${encodeURIComponent(trimmedQuery)}`
    : `/#/search?q=${encodeURIComponent(trimmedQuery)}`

  useEffect(() => setQuery(initialQuery), [initialQuery])

  useEffect(() => {
    const currentVersion = ++requestVersion.current
    let active = true
    if (!canSearch) {
      setMatches(emptyMatches)
      setLoading(false)
      setError('')
      setActiveIndex(-1)
      return () => { active = false }
    }
    setLoading(true)
    setError('')
    const controller = new AbortController()
    const timeout = window.setTimeout(() => {
      const params = new URLSearchParams(/^https?:\/\//i.test(trimmedQuery) ? { url: trimmedQuery } : { q: trimmedQuery })
      dataSource.request(`/api/search?${params}`, { headers: { Accept: 'application/json' }, signal: controller.signal })
        .then(async response => {
          const payload = await response.json() as SearchResultsPayload & { error?: string }
          if (!response.ok) throw new Error(payload.error || 'Search could not be completed.')
          if (!active || currentVersion !== requestVersion.current) return
          setMatches({ practices: payload.practices ?? [], replies: payload.replies ?? [], listings: payload.listings ?? [] })
        })
        .catch(cause => {
          if (!active || currentVersion !== requestVersion.current) return
          setMatches(emptyMatches)
          setError(cause instanceof Error ? cause.message : 'Search could not be completed.')
        })
        .finally(() => {
          if (active && currentVersion === requestVersion.current) setLoading(false)
        })
    }, 220)
    return () => {
      active = false
      window.clearTimeout(timeout)
      controller.abort()
    }
  }, [canSearch, dataSource, trimmedQuery])

  useEffect(() => {
    function closeOutside(event: PointerEvent) {
      if (event.target instanceof Node && !containerRef.current?.contains(event.target)) {
        setOpen(false)
        setSearchFocused(false)
      }
    }
    document.addEventListener('pointerdown', closeOutside)
    return () => document.removeEventListener('pointerdown', closeOutside)
  }, [])

  const questionMatches = matches.practices.filter(item => item.kind === 'question')
  const practiceMatches = matches.practices.filter(item => item.kind !== 'question')
  const resultCount = matches.practices.length + matches.replies.length + matches.listings.length
  const displayedPractices = practiceMatches.slice(0, 3)
  const displayedQuestions = questionMatches.slice(0, 3)
  const displayedReplies = matches.replies.slice(0, 3)
  const displayedListings = matches.listings.slice(0, 3)
  const optionCount = displayedPractices.length + displayedQuestions.length + displayedReplies.length + displayedListings.length

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!canSearch) return
    setOpen(false)
    window.location.assign(searchUrl)
  }

  function handleInputKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Escape') {
      if (open) {
        event.preventDefault()
        setOpen(false)
      }
      return
    }
    if (event.key === 'ArrowDown' && optionCount > 0) {
      event.preventDefault()
      setActiveIndex(0)
      containerRef.current?.querySelector<HTMLAnchorElement>('[data-search-option]')?.focus()
    }
  }

  function handleOptionKeyDown(event: KeyboardEvent<HTMLAnchorElement>, index: number) {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const nextIndex = event.key === 'ArrowDown'
        ? Math.min(index + 1, optionCount - 1)
        : Math.max(index - 1, 0)
      setActiveIndex(nextIndex)
      containerRef.current?.querySelectorAll<HTMLAnchorElement>('[data-search-option]')[nextIndex]?.focus()
    } else if (event.key === 'Escape') {
      event.preventDefault()
      inputRef.current?.focus()
      setOpen(false)
    }
  }

  function optionProps(index: number) {
    return {
      'data-search-option': true,
      'aria-current': activeIndex === index ? 'true' as const : undefined,
      onFocus: () => setActiveIndex(index),
      onKeyDown: (event: KeyboardEvent<HTMLAnchorElement>) => handleOptionKeyDown(event, index),
      onClick: () => setOpen(false),
    }
  }

  const inputId = variant === 'home' ? 'home-global-search-input' : 'global-search-input'
  const resultsId = variant === 'home' ? 'home-global-search-results' : 'global-search-results'
  const label = variant === 'home' ? 'What would you like to do better?' : 'Search Practices, Questions, Skills and Bundles'
  const placeholder = variant === 'home' ? 'Search by task or goal' : 'Search'
  return <div className={`global-search${variant === 'home' ? ' global-search-home' : ''}`} ref={containerRef}>
    <form role="search" onSubmit={submit}>
      <label className="visually-hidden" htmlFor={inputId}>{label}</label>
      <input
        id={inputId}
        ref={inputRef}
        type="search"
        value={query}
        onChange={event => { setQuery(event.target.value); setOpen(true); setActiveIndex(-1) }}
        onFocus={() => { setSearchFocused(true); if (canSearch) setOpen(true) }}
        onBlur={event => { if (!containerRef.current?.contains(event.relatedTarget as Node | null)) setSearchFocused(false) }}
        onKeyDown={handleInputKeyDown}
        autoComplete="off"
        placeholder={placeholder}
        aria-autocomplete="list"
        aria-controls={resultsId}
        aria-expanded={open && canSearch}
      />
      <button type="submit" aria-label="Search" onClick={() => { if (!canSearch) inputRef.current?.focus() }}><span aria-hidden="true">⌕</span></button>
    </form>
    {searchFocused && !canSearch && <p className="global-search-disclosure global-search-disclosure-hint">Search text is sent to LunaRoute to find related community posts.</p>}
    {open && canSearch && <div id={resultsId} className="global-search-results" role="region" aria-label="Search results">
      {!/^https?:\/\//i.test(trimmedQuery) && <p className="global-search-disclosure">Search text is sent to LunaRoute to find related community posts.</p>}
      {loading && <p className="global-search-status" role="status">Searching…</p>}
      {error && <p className="global-search-status" role="alert">{error}</p>}
      {!loading && !error && resultCount === 0 && <p className="global-search-status">No matches found.</p>}
      {!loading && !error && resultCount > 0 && <>
        {displayedPractices.length > 0 && <SearchSection title="Practices">
          {displayedPractices.map((item, index) => <a className="global-search-result" href={resultHref(item.permalink, `/#/practices/${encodeURIComponent(item.id)}`, preview)} key={item.id} {...optionProps(index)}>
              <strong>{item.author.display_name || 'Contributor'}</strong>
              <span>{documentSummary(item.body) || 'Practice'}</span>
            </a>)}
        </SearchSection>}
        {displayedQuestions.length > 0 && <SearchSection title="Questions">
          {displayedQuestions.map((item, index) => <a className="global-search-result" href={resultHref(item.permalink, `/#/practices/${encodeURIComponent(item.id)}`, preview)} key={item.id} {...optionProps(displayedPractices.length + index)}>
              <strong>{item.author.display_name || 'Contributor'}</strong>
              <span>{documentSummary(item.body) || 'Question'}</span>
            </a>)}
        </SearchSection>}
        {matches.replies.length > 0 && <SearchSection title="Comments">
          {displayedReplies.map((item, index) => {
            const optionIndex = displayedPractices.length + displayedQuestions.length + index
            const fallback = `/#/${item.artifact_id ? 'artifacts' : 'practices'}/${encodeURIComponent(item.artifact_id || item.practice_id || '')}?reply=${encodeURIComponent(item.id)}`
            return <a className="global-search-result" href={resultHref(item.permalink, fallback, preview)} key={item.id} {...optionProps(optionIndex)}>
              <strong>{item.author.display_name || 'Contributor'} commented</strong>
              <span>{documentSummary(item.body) || 'Comment'}</span>
            </a>
          })}
        </SearchSection>}
        {matches.listings.length > 0 && <SearchSection title="Skills and Bundles">
          {displayedListings.map((item, index) => {
            const optionIndex = displayedPractices.length + displayedQuestions.length + displayedReplies.length + index
            return <a className="global-search-result" href={resultHref(item.permalink, `/#/artifacts/${encodeURIComponent(item.id)}`, preview)} key={item.id} {...optionProps(optionIndex)}>
              <span className={`global-search-kind global-search-kind-${item.category}`}>{item.category}</span>
              <strong>{item.title || item.name}</strong>
              <span>{item.description || item.profileName || item.author?.display_name || 'Shared artifact'}</span>
            </a>
          })}
        </SearchSection>}
        <a className="global-search-all" href={searchUrl} onClick={() => setOpen(false)}>View search results for “{trimmedQuery}”</a>
      </>}
    </div>}
  </div>
}
