type Metadata = { title?: string; image?: string }
const cache = new Map<string, { expires: number; result: Promise<Metadata>; data?: Metadata }>()

export function cachedPreviewMetadata(url: string) {
  const entry = cache.get(url)
  return entry && entry.expires > Date.now() ? entry.data : undefined
}

// Feed, reply and editor cards for the same destination share the request.
export function getPreviewMetadata(url: string, request: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response> = fetch): Promise<Metadata> {
  const cached = cache.get(url)
  if (cached && cached.expires > Date.now()) return cached.result
  const result: Promise<Metadata> = request(`/api/preview?url=${encodeURIComponent(url)}`, {
    credentials: 'omit', referrerPolicy: 'no-referrer',
  }).then(async response => {
    if (!response.ok) throw new Error('Preview unavailable')
    const data = await response.json()
    const metadata = {
      title: typeof data.title === 'string' ? data.title : undefined,
      image: typeof data.image === 'string' && /^https:\/\//i.test(data.image) ? data.image : undefined,
    }
    const entry = cache.get(url)
    if (entry?.result === result) entry.data = metadata
    return metadata
  }).catch(() => {
    if (cache.get(url)?.result === result) cache.delete(url)
    return {}
  })
  cache.set(url, { expires: Date.now() + 600_000, result })
  if (cache.size > 256) cache.delete(cache.keys().next().value!)
  return result
}

export type { Metadata }
