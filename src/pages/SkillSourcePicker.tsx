import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { FormField } from '../components/ui/form-field'
import { Input } from '../components/ui/input'
import { Button } from '../components/ui/button'
import { useAppDataSource } from '../data/app-data-source'

interface Listing { id: string; permalink: string; title: string }
interface Candidate {
  sourceUrl: string
  title: string
  description: string
  instructionsMarkdown: string
  existingItems: Listing[]
}
type Preview = { kind: 'github'; candidates: Candidate[] } | { kind: 'artifact'; item: Listing & { viewer_can_edit: boolean } }

export function SkillSourcePicker({ source, onChange, onSelect, onMissing, onAwaitingSelection }: {
  source: string
  onChange: (url: string) => void
  onSelect: (candidate: Candidate) => void
  onMissing: () => void
  onAwaitingSelection: (pending: boolean) => void
}) {
  const dataSource = useAppDataSource()
  const [preview, setPreview] = useState<Preview | null>(null)
  const [chosen, setChosen] = useState<Candidate | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const pending = useRef<AbortController | null>(null)
  useEffect(() => () => pending.current?.abort(), [])

  function choose(candidate: Candidate) {
    setChosen(candidate)
    onAwaitingSelection(false)
    onSelect(candidate)
  }

  async function load() {
    pending.current?.abort()
    const controller = new AbortController()
    pending.current = controller
    onAwaitingSelection(true)
    setLoading(true)
    setError('')
    setChosen(null)
    setPreview(null)
    try {
      const response = await dataSource.request('/api/artifact-source-preview', {
        method: 'POST', signal: controller.signal, headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sourceUrl: source.trim() }),
      })
      const result = await response.json()
      if (controller.signal.aborted) return
      if (!response.ok) throw new Error(result.error || 'Could not load the link.')
      setPreview(result)
      if (result.kind === 'github' && result.candidates.length === 0) {
        onMissing()
        onAwaitingSelection(false)
      }
      if (result.kind === 'github' && result.candidates.length === 1) choose(result.candidates[0])
    } catch (cause) {
      if (!controller.signal.aborted) {
        onAwaitingSelection(false)
        setError(cause instanceof Error ? cause.message : 'Could not load the link.')
      }
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }

  return <div className="artifact-source-import">
    <FormField label="Source URL (optional)">{props =>
      <div className="artifact-source-row">
        <Input {...props} type="url" value={source} onChange={event => {
          pending.current?.abort()
          onAwaitingSelection(false)
          setLoading(false)
          setChosen(null)
          setPreview(null)
          setError('')
          onChange(event.target.value)
        }} placeholder="Paste a link" />
        <Button type="button" variant="outline" disabled={!source.trim() || loading}
          onClick={() => void load()}>{loading ? 'Loading…' : 'Load from URL'}</Button>
      </div>}
    </FormField>
    {chosen?.instructionsMarkdown && <details><summary>Preview detected instructions</summary>
      <pre className="artifact-source-preview">{chosen.instructionsMarkdown}</pre>
    </details>}
    {!!chosen?.existingItems?.length && <div>Already listed on Open Practices
      <ul>{chosen.existingItems.map(item => <li key={item.id}><Link to={item.permalink}>{item.title}</Link></li>)}</ul>
    </div>}
    {error && <p role="alert">{error}</p>}
    {preview?.kind === 'artifact' && <div>
      <p>This link opens the published Skill <Link to={preview.item.permalink}>{preview.item.title}</Link>. Clear the URL to publish your own instructions.</p>
      <div className="artifact-create-actions">
        {preview.item.viewer_can_edit && <Link to={preview.item.permalink + '?edit=1'}>Edit this Skill</Link>}
        <Link to={'/?about=' + encodeURIComponent(preview.item.id)}>Cite this Skill in a Practice</Link>
      </div>
    </div>}
    {!chosen && preview?.kind === 'github' && (preview.candidates.length ? <div>
      <p>Select the Skill to publish.</p>
      <ul>{preview.candidates.map(candidate => <li key={candidate.sourceUrl}>
        <Button type="button" variant="link" onClick={() => choose(candidate)}>{candidate.title}</Button>
        <p>{candidate.description}</p><small>{candidate.sourceUrl}</small>
      </li>)}</ul>
    </div> : <div>
      <p>No SKILL.md found. You can keep the repository link and write the instructions here.</p>
    </div>)}
  </div>
}
