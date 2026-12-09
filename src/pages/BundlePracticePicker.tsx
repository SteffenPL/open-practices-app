import { useEffect, useState } from 'react'
import { useAppDataSource } from '../data/app-data-source'
import { Button } from '../components/ui/button'
import { Input } from '../components/ui/input'
import type { ArtifactCardItem, PracticeItem } from './PracticeEditor'

function practiceExcerpt(practice: PracticeItem): string {
  function text(node: unknown): string {
    if (!node || typeof node !== 'object') return ''
    const value = node as { text?: unknown; children?: unknown[] }
    return (typeof value.text === 'string' ? value.text : '') + (Array.isArray(value.children) ? value.children.map(text).join('') : '')
  }
  const excerpt = practice.body ? text(practice.body.root).replace(/\s+/g, ' ').trim() : ''
  return excerpt.length > 180 ? `${excerpt.slice(0, 177).trimEnd()}…` : excerpt || 'Practice'
}

export function BundlePracticePicker({ profileId, linked, selected, onChange }: {
  profileId: string
  linked?: ArtifactCardItem['practices']
  selected: string[]
  onChange: (ids: string[]) => void
}) {
  const dataSource = useAppDataSource()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [items, setItems] = useState<PracticeItem[]>([])
  const [labels, setLabels] = useState<Record<string, string>>(
    () => Object.fromEntries((linked || []).map(item => [item.practice_id, item.excerpt])))
  const [status, setStatus] = useState('')
  useEffect(() => {
    if (!open) return
    let active = true
    setItems([])
    setStatus('Loading Practices…')
    const search = query.trim()
    const url = search ? '/api/search?' + new URLSearchParams({ q: search })
      : `/api/profile/${encodeURIComponent(profileId)}/practices`
    const timer = window.setTimeout(async () => {
      try {
        const response = await dataSource.request(url, { headers: { Accept: 'application/json' } })
        if (!response.ok) throw new Error()
        const payload = await response.json()
        if (!active) return
        const found = (search ? payload.practices : payload.items) as PracticeItem[]
        setItems(found)
        setStatus(found.length ? '' : search ? 'No matching Practices.' : 'No published Practices on your profile.')
      } catch {
        if (active) setStatus('Could not load Practices.')
      }
    }, search ? 200 : 0)
    return () => { active = false; window.clearTimeout(timer) }
  }, [dataSource, open, profileId, query])

  return <details className="rounded-md border p-3" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>Add existing Practices</summary>
    <div className="mt-3 grid gap-2">
      {selected.filter(id => !items.some(item => item.id === id)).map(id => <div key={id} className="flex items-baseline justify-between gap-2">
        <span>{labels[id] || id}</span>
        <Button type="button" variant="link" onClick={() => onChange(selected.filter(value => value !== id))}>Remove</Button>
      </div>)}
      <Input aria-label="Search public Practices" placeholder="Search public Practices" value={query} onChange={event => setQuery(event.target.value)} />
      {status && <p role="status">{status}</p>}
      {items.map(item => {
        const excerpt = practiceExcerpt(item)
        return <label key={item.id} className="flex items-start gap-2">
          <input type="checkbox" checked={selected.includes(item.id)} onChange={event => {
            setLabels(current => ({ ...current, [item.id]: excerpt }))
            onChange(event.target.checked ? [...selected, item.id] : selected.filter(id => id !== item.id))
          }} />
          <span>{excerpt}</span>
        </label>
      })}
    </div>
  </details>
}
