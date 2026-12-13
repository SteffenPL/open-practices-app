import { FormField } from '../components/ui/form-field'
import { Input } from '../components/ui/input'
import { Button } from '../components/ui/button'
import { useEffect, useState } from 'react'
import { PracticeEditor, type ArtifactCardItem } from './PracticeEditor'
import { notifyProfileActivity } from './useProfileRevision'
import { useAppDataSource } from '../data/app-data-source'
import { BundlePracticePicker } from './BundlePracticePicker'
import { SkillSourcePicker } from './SkillSourcePicker'

export type ListingCategory = 'skill' | 'bundle'
interface Example { name: string; url: string }

function artifactBody(value?: string): Record<string, unknown> | undefined {
  if (!value) return undefined
  try { return JSON.parse(value) as Record<string, unknown> } catch { return undefined }
}

export function ArtifactAuthoring({ profileId, artifact, category: fixedCategory, initiallyOpen = false, onSaved }: { profileId: string; artifact?: ArtifactCardItem; category?: ListingCategory; initiallyOpen?: boolean; onSaved?: () => void }) {
  const dataSource = useAppDataSource()
  const [category, setCategory] = useState<ListingCategory>(artifact?.category || fixedCategory || 'skill')
  const [composing, setComposing] = useState(Boolean(artifact) || initiallyOpen)
  const [title, setTitle] = useState(artifact?.title || '')
  const [description, setDescription] = useState(artifact?.description || '')
  const [readerDescription, setReaderDescription] = useState(artifact?.readerDescription || '')
  const [source, setSource] = useState(artifact?.sourceUrl || '')
  const [awaitingSourceSelection, setAwaitingSourceSelection] = useState(false)
  const [needsLocalInstructions, setNeedsLocalInstructions] = useState(false)
  const [sharePath, setSharePath] = useState('')
  const [error, setError] = useState('')
  const createCategories: ListingCategory[] = fixedCategory ? [fixedCategory] : ['skill', 'bundle']
  const [examples, setExamples] = useState<Record<ListingCategory, Example[]>>({ skill: [], bundle: [] })
  const [hasCategoryItems, setHasCategoryItems] = useState<Record<ListingCategory, boolean>>({ skill: false, bundle: false })
  const [selectedPracticeIds, setSelectedPracticeIds] = useState<string[]>(artifact?.practices?.map(practice => practice.practice_id) || [])

  useEffect(() => {
    let active = true
    dataSource.request(`/api/profile/${encodeURIComponent(profileId)}/artifacts`, { cache: 'no-store', headers: { Accept: 'application/json' } })
      .then(async response => response.ok ? await response.json() : null)
      .then(payload => {
        if (!active || !payload) return
        if (payload.examples) setExamples(payload.examples as Record<ListingCategory, Example[]>)
        const items = Array.isArray(payload.items) ? payload.items as ArtifactCardItem[] : []
        setHasCategoryItems({ skill: items.some(item => item.category === 'skill'), bundle: items.some(item => item.category === 'bundle') })
      })
      .catch(() => undefined)
    return () => { active = false }
  }, [dataSource, profileId])

  useEffect(() => {
    if (!composing || !title.trim()) { setSharePath(''); return }
    const params = new URLSearchParams({ profileId, category, title, ...(artifact ? { exclude: artifact.id } : {}) })
    let active = true
    dataSource.request(`/api/artifact-address?${params}`, { headers: { Accept: 'application/json' } })
      .then(async response => response.ok ? await response.json() as { shortPath: string | null } : null)
      .then(value => { if (active && value) setSharePath(value.shortPath || '') })
      .catch(() => { if (active) setSharePath('') })
    return () => { active = false }
  }, [dataSource, profileId, category, title, composing, artifact])

  function start(nextCategory: ListingCategory) {
    setCategory(nextCategory)
    setTitle('')
    setDescription('')
    setReaderDescription('')
    setSource('')
    setNeedsLocalInstructions(false)
    setAwaitingSourceSelection(false)
    setSelectedPracticeIds([])
    setError('')
    setComposing(true)
  }

  function close() {
    setComposing(false)
    setError('')
    onSaved?.()
  }

  return <section className="artifact-authoring-section" aria-label="Create a Skill or Bundle">
    {!artifact && !composing && <div className="artifact-create-actions">{createCategories.map(value => <Button key={value} className="create-button" type="button" disabled={dataSource.mode === 'preview'} onClick={() => start(value)}>＋ New {value === 'skill' ? 'Skill' : 'Bundle'}</Button>)}</div>}
    {composing && <div className="artifact-authoring" data-category={category}>
      {category === 'skill' && <SkillSourcePicker source={source}
        onChange={url => { setSource(url); setNeedsLocalInstructions(false) }}
        onMissing={() => setNeedsLocalInstructions(true)}
        onAwaitingSelection={setAwaitingSourceSelection}
        onSelect={candidate => {
          setSource(candidate.sourceUrl)
          setTitle(candidate.title)
          setDescription(candidate.description)
          setNeedsLocalInstructions(false)
        }} />}
      {category === 'bundle' && <details className="artifact-github"><summary>Link GitHub (optional)</summary><FormField label="Public repository or folder URL">{props => <Input {...props} type="url" value={source} onChange={event => setSource(event.target.value)} placeholder="https://github.com/owner/repo/tree/main/folder" />}</FormField>{source && <p>Agents can use linked GitHub material as the source for current setup details.</p>}</details>}
      <p className="text-sm font-medium">For humans</p>
      <FormField label="Title">{props => <Input {...props} required value={title} onChange={event => setTitle(event.target.value)} />}</FormField>
      <FormField label="Description (optional)">{props => <textarea {...props} rows={3} maxLength={2000} value={readerDescription} onChange={event => setReaderDescription(event.target.value)} />}</FormField>
      {sharePath && <p className="text-sm text-muted-foreground">Short URL · {sharePath}</p>}
      <p className="text-sm font-medium">For agents</p>
      {category === 'skill' && <FormField label="When should an agent use this Skill?">{props => <textarea {...props} rows={2} placeholder="When should an agent use this Skill?" value={description} onChange={event => setDescription(event.target.value)} />}</FormField>}
      {category === 'bundle' && <BundlePracticePicker profileId={profileId} linked={artifact?.practices}
        selected={selectedPracticeIds} onChange={setSelectedPracticeIds} />}
      <PracticeEditor initialAgents={artifact?.agents} key={artifact?.id || `new-${category}`} initialBody={artifactBody(artifact?.instructions)} artifactCategory={category} artifactTitle={title} artifactDescription={description} artifactReaderDescription={readerDescription} artifactSource={source} artifactPracticeIds={selectedPracticeIds} requireLocalInstructions={needsLocalInstructions} awaitingSourceSelection={awaitingSourceSelection} onCancel={category === 'skill' ? close : undefined}
        editUrl={artifact ? `/api/artifacts/${encodeURIComponent(artifact.id)}` : undefined} onArtifactSaved={() => { setComposing(false); setError(''); notifyProfileActivity(); onSaved?.() }} onPublished={() => {}} />
      {category === 'bundle' && !artifact && !hasCategoryItems[category] && examples[category].length > 0 && <div className="listing-empty"><h3>Examples</h3><ul>{examples[category].map(example => <li key={example.url}><a href={example.url} target="_blank" rel="noreferrer">{example.name}</a></li>)}</ul></div>}
      {category === 'bundle' && <Button variant="outline" type="button" onClick={close}>Cancel</Button>}
      {error && <p role="alert" className="listing-error">{error}</p>}
    </div>}
  </section>
}
