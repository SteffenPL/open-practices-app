import { useEffect, useState, type ReactNode } from 'react'
import { Check, ChevronDown, Copy, ExternalLink } from 'lucide-react'
import { useAppDataSource } from '../data/app-data-source'
import { Button } from './ui/button'

export interface ArtifactMetadataProps {
  category: 'skill' | 'bundle'
  permalink: string
  shortPath?: string | null
  sourceUrl?: string
  owner?: boolean
  isDetail?: boolean
  hasReaderDescription?: boolean
  localInstructions?: ReactNode
  agentDescription?: string
}

function isSkillFileUrl(sourceUrl?: string): boolean {
  if (!sourceUrl) return false
  try {
    const source = new URL(sourceUrl)
    return source.protocol === 'https:' && source.hostname === 'github.com' &&
      /^\/[^/]+\/[^/]+\/blob\/.+\/SKILL\.md$/.test(source.pathname) && !source.search && !source.hash
  } catch { return false }
}

export function ArtifactMetadata({ category, permalink, shortPath, sourceUrl, owner, isDetail = false, hasReaderDescription = false, localInstructions, agentDescription }: ArtifactMetadataProps) {
  const dataSource = useAppDataSource()
  const [expanded, setExpanded] = useState(!hasReaderDescription && (!sourceUrl || isDetail))
  const [html, setHtml] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(false)
  const [copied, setCopied] = useState(false)
  const [copyFailed, setCopyFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const hasLocalInstructions = Boolean(localInstructions)
  const path = shortPath || permalink
  const url = new URL(path, window.location.origin).href
  const prompt = category === 'skill'
    ? isSkillFileUrl(sourceUrl) ? `Use the skill at ${sourceUrl}` : `Use the Skill at ${url}`
    : `Follow the Bundle setup at ${url}`

  useEffect(() => {
    if (!expanded || dataSource.mode === 'preview' || html || (hasLocalInstructions && !sourceUrl)) return
    const controller = new AbortController()
    let active = true
    setLoading(true)
    setError(false)
    dataSource.request(`${permalink}?view=instructions`, { headers: { Accept: 'text/html' }, signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error('Could not load instructions')
        const contentType = response.headers.get('content-type') || ''
        if (!contentType.toLowerCase().includes('text/html')) throw new Error('Unexpected instructions response')
        const fragment = await response.text()
        const parsed = new DOMParser().parseFromString(fragment, 'text/html')
        const root = parsed.body.firstElementChild
        if (parsed.body.children.length !== 1 || !root || root.tagName !== 'SECTION' || !root.classList.contains('artifact-instructions')) throw new Error('Unexpected instructions fragment')
        return root.outerHTML
      })
      .then(fragment => {
        if (!active) return
        setHtml(fragment)
      })
      .catch(() => { if (active) setError(true) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false; controller.abort() }
  }, [attempt, dataSource, expanded, hasLocalInstructions, html, permalink, sourceUrl])

  async function copyPrompt() {
    try { await navigator.clipboard.writeText(prompt); setCopied(true); setCopyFailed(false); window.setTimeout(() => setCopied(false), 1800) }
    catch { setCopied(false); setCopyFailed(true) }
  }

  return <section aria-label="Agent instructions" className="artifact-reader">
    <div className="artifact-reader-toolbar">
      <Button type="button" variant="ghost" size="sm" aria-expanded={expanded} onClick={() => setExpanded(value => !value)}>
        <ChevronDown className={`artifact-reader-chevron${expanded ? ' is-expanded' : ''}`} aria-hidden="true" />
        {category === 'skill' ? 'Skill instructions' : 'Bundle setup'}
      </Button>
      <div className="artifact-reader-links">
        {sourceUrl && <a href={sourceUrl} target="_blank" rel="noreferrer"><ExternalLink aria-hidden="true" /> View on GitHub</a>}
        <Button type="button" variant="ghost" size="sm" onClick={() => void copyPrompt()} aria-label="Copy prompt" title="Copy prompt">
          {copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />} {copied ? 'Copied' : 'Copy prompt'}
        </Button>
        {category === 'skill' && !sourceUrl && <a href={`${permalink}?download=1`}>Download SKILL.md</a>}
        {shortPath && <a href={permalink}>Permalink</a>}
        {!shortPath && owner && <a href="/#/settings?tab=accounts">Link GitHub for a short URL</a>}
      </div>
    </div>
    {expanded && <div className="artifact-reader-content">
      {dataSource.mode === 'preview' || (localInstructions && !sourceUrl)
        ? <>{agentDescription && <p>{agentDescription}</p>}{localInstructions}</>
        : html
        ? <div dangerouslySetInnerHTML={{ __html: html }} />
        : loading ? <p role="status">Loading instructions…</p>
        : error ? <p role="alert">Instructions could not be loaded. <button type="button" className="artifact-reader-retry" onClick={() => { setError(false); setLoading(true); setAttempt(value => value + 1) }}>Retry</button></p>
        : null}
    </div>}
    {copied && <span className="sr-only" role="status">Copied.</span>}
    {copyFailed && <p role="alert">Copy failed. Select and copy this prompt: <code>{prompt}</code></p>}
  </section>
}
