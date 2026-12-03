import { useCallback, useEffect, useState } from 'react'
import { listPublicPractices, practiceTools, type PublicPractice } from '../lib/publicApi'
import { TimelineFeed } from './TimelineFeed'
import type { PracticeToolLink } from '../lib/elementService'
import type { PracticeMention } from '../lib/mentionService'

const PAGE_SIZE = 10

export function TimelinePage({ searchQuery, onSearchChange }: { searchQuery: string; onSearchChange: (value: string) => void }) {
  const [practices, setPractices] = useState<PublicPractice[]>([])
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [more, setMore] = useState(false)
  const [tools, setTools] = useState<Record<string, PracticeToolLink[]>>({})
  const [mentions, setMentions] = useState<Record<string, PracticeMention[]>>({})

  const load = useCallback(async (from: number, replace: boolean) => {
    if (replace) setLoading(true)
    else setLoadingMore(true)
    try {
      const result = await listPublicPractices(Math.floor(from / PAGE_SIZE) + 1, PAGE_SIZE)
      const page = result.items
      const pageMentions = Object.fromEntries(page.map(post => [post.id, post.mentions ?? []])) as Record<string, PracticeMention[]>
      const pageTools = Object.fromEntries(page.map(post => [post.id, practiceTools(post)])) as Record<string, PracticeToolLink[]>
      setTools(previous => replace ? pageTools : { ...previous, ...pageTools })
      setMentions(previous => replace ? pageMentions : { ...previous, ...pageMentions })
      setPractices(previous => replace ? page : [...previous, ...page])
      setMore(result.has_more ?? page.length === PAGE_SIZE)
      setError(null)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not load practices.')
    } finally {
      setLoading(false)
      setLoadingMore(false)
    }
  }, [])

  useEffect(() => {
    void load(0, true)
  }, [load])

  return (
    <TimelineFeed
      practices={practices}
      tools={tools}
      mentions={mentions}
      searchQuery={searchQuery}
      onSearchChange={onSearchChange}
      loading={loading}
      loadingMore={loadingMore}
      error={error}
      onLoadMore={() => void load(practices.length, false)}
      hasMore={more}
    />
  )
}
