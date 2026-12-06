import { mentionSuggestions, resolveMentionTool } from '../lib/mentionIdentity'
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { ToolEditor } from '../components/ToolEditor'
import { ImportForm } from '../components/ImportForm'
import { LegacyPracticeNotes } from '../components/LegacyPracticeNotes'
import { InstallList } from '../components/MentionSetup'
import { PracticeText } from '../components/PracticeText'
import { listTools, type CatalogTool } from '../lib/catalogService'
import { listPracticeMentions, saveMentionPractice, type PracticeMention } from '../lib/mentionService'
import { getElements } from '../lib/elementService'
import { getPractice, imageUrl, uploadPracticeImage } from '../lib/practiceService'
import { generateInstallBlock, installOSLabels, useInstallOS, type InstallCommands } from '../lib/installCommands'
import { InstallOSPicker } from '../components/InstallOSPicker'
import { activePracticeMention, parsePracticeLink, tokenizePracticeText } from '../lib/practiceText'
import { describeSaveError } from '../lib/saveError'
import type { Element, Practice } from '../lib/types'
import { GUIDED_CLOSING_MARKER } from './guidedPracticeContent'

import './writing-canvas.css'

type Anchor = { start: number; end: number; query: string }

function visibleCharacterCount(value: string): number {
  return tokenizePracticeText(value).reduce((total, token) => {
    if (token.kind === 'code') return total + token.text.replace(/^`+|`+$/g, '').length
    if (token.kind === 'quote') return total + token.text.length
    if (token.kind === 'link') return total + (parsePracticeLink(token.text)?.label.length ?? token.text.length)
    return total + token.text.length
  }, 0)
}

export function MentionPracticeEditor() {
  const { id } = useParams()
  const { session, loading, signInWithGoogle } = useAuth()
  if (loading) return <main className="page" role="status">Loading account…</main>
  if (!session) return <main className="page"><div className="card"><h1>Sign in to write a practice</h1><button onClick={() => void signInWithGoogle()}>Continue with Google</button></div></main>
  return <Composer key={`${session.user.id}:${id ?? 'new'}`} id={id} userId={session.user.id} />
}

function Composer({ id, userId }: { id?: string; userId: string }) {
  const navigate = useNavigate()
  const [os] = useInstallOS()
  const [overrides, setOverrides] = useState<InstallCommands>({})
  const input = useRef<HTMLTextAreaElement>(null)
  const locked = useRef(false)
  const createRequestId = useRef<string | null>(null)
  const [ready, setReady] = useState(false)
  const [original, setOriginal] = useState<Practice | null>(null)
  const [legacy, setLegacy] = useState<Element[]>([])
  const [tools, setTools] = useState<CatalogTool[]>([])
  const [oldMentions, setOldMentions] = useState<PracticeMention[]>([])
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [image, setImage] = useState<string | null>(null)
  const [significant, setSignificant] = useState(false)
  const [saving, setSaving] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')
  const [anchor, setAnchor] = useState<Anchor | null>(null)
  const [createAnchor, setCreateAnchor] = useState<Anchor | null>(null)
  const [highlight, setHighlight] = useState(-1)
  const [suggestionTop, setSuggestionTop] = useState<number>()
  const [longPost, setLongPost] = useState(false)
  const [linkForm, setLinkForm] = useState(false)
  const [linkText, setLinkText] = useState('')
  const [linkUrl, setLinkUrl] = useState('https://')
  const [linkError, setLinkError] = useState('')
  const [linkRange, setLinkRange] = useState<{ start: number; end: number } | null>(null)

  useEffect(() => {
    let active = true
    async function load() {
      const [catalog, record, existing, elements] = await Promise.all([
        listTools(), id ? getPractice(id) : null,
        id ? listPracticeMentions(id) : [], id ? getElements(id) : [],
      ])
      if (!active) return
      if (id && (!record || record.author_id !== userId)) throw new Error('You can only edit your own practices.')
      setTools(catalog)
      if (record) {
        let content = record.body
        if (!record.mention_format) {
          content = content.replace(GUIDED_CLOSING_MARKER, '').trim()
          const present = new Set(tokenizePracticeText(content).filter(token => token.kind === 'mention').map(token => token.text.toLowerCase()))
          const linked = new Set(elements.flatMap(element => element.options.map(option => option.tool_id)))
          const additions = catalog.filter(tool => linked.has(tool.id) || tool.aliases?.some(alias => linked.has(alias.id)))
            .map(tool => '#' + tool.slug).filter(token => !present.has(token.toLowerCase()))
          if (additions.length) content += '\n\n' + additions.join(' ')
        }
        setOriginal(record)
        setOverrides(record.install_overrides ?? {})
        setTitle(record.title ?? '')
        setBody(content)
        setLegacy(elements)
        setOldMentions(existing)
        setImage(record.image_path)
      }
      setReady(true)
    }
    void load().catch(cause => { if (active) setError(describeSaveError(cause)) })
    return () => { active = false }
  }, [id, userId])

  const lookup = new Map(oldMentions.map(mention => [mention.token, mention.tool]))
  const savedSetup = new Map(oldMentions.map(mention => [mention.tool_id, mention]))
  const mentions: PracticeMention[] = []
  for (const token of tokenizePracticeText(body)) {
    if (token.kind !== 'mention') continue
    const tool = lookup.get(token.text) ?? resolveMentionTool(token.text, tools)
    if (tool) mentions.push({ tool_id: tool.id, token: token.text, tool, position: mentions.length,
      install_command: savedSetup.get(tool.id)?.install_command ?? null, notes: savedSetup.get(tool.id)?.notes ?? null })
  }
  const generated = generateInstallBlock(mentions, os)
  const visibleLength = visibleCharacterCount(body)
  const hasOverride = overrides[os] !== undefined
  const osName = installOSLabels[os]
  function resetOverride() {
    setOverrides(previous => {
      const next = { ...previous }
      delete next[os]
      return next
    })
  }
  const matches = anchor ? mentionSuggestions(anchor.query, tools) : []
  const allowCreate = !!anchor?.query.trim() && !anchor.query.includes('::')
  const optionsCount = matches.length + Number(allowCreate)
  const canSave = ready && !saving && !uploading && !createAnchor

  function showCompletions(value: string, caret: number) {
    const active = activePracticeMention(value, caret)
    setAnchor(active)
    const field = input.current
    if (active && field) {
      const mirror = document.createElement('div')
      const style = getComputedStyle(field)
      Object.assign(mirror.style, { position: 'fixed', visibility: 'hidden', pointerEvents: 'none',
        boxSizing: 'border-box', width: field.clientWidth + 'px', whiteSpace: 'pre-wrap',
        overflowWrap: 'break-word', font: style.font, lineHeight: style.lineHeight,
        letterSpacing: style.letterSpacing, padding: style.padding })
      mirror.textContent = value.slice(0, caret)
      const marker = document.createElement('span')
      marker.textContent = '\u200b'
      mirror.append(marker)
      document.body.append(mirror)
      setSuggestionTop(Math.min(field.clientHeight, Math.max(0, marker.offsetTop + parseFloat(style.lineHeight) - field.scrollTop)))
      mirror.remove()
    }
    setHighlight(-1)
  }
  function insertText(value: string, selectOffset = value.length) {
    const field = input.current
    const start = field?.selectionStart ?? body.length
    const end = field?.selectionEnd ?? start
    const next = body.slice(0, start) + value + body.slice(end)
    setBody(next)
    setAnchor(null)
    requestAnimationFrame(() => {
      field?.focus()
      field?.setSelectionRange(start + selectOffset, start + selectOffset)
    })
  }
  function insertToolTrigger() {
    const field = input.current
    const start = field?.selectionStart ?? body.length
    const end = field?.selectionEnd ?? start
    const next = body.slice(0, start) + '#' + body.slice(end)
    const caret = start + 1
    setBody(next)
    requestAnimationFrame(() => {
      field?.focus()
      field?.setSelectionRange(caret, caret)
      showCompletions(next, caret)
    })
  }
  function toggleLinkForm() {
    if (linkForm) { setLinkForm(false); return }
    const field = input.current
    const start = field?.selectionStart ?? body.length
    const end = field?.selectionEnd ?? start
    const selected = body.slice(start, end)
    const current = parsePracticeLink(selected)
    setLinkRange(current ? { start, end } : null)
    setLinkText(current?.label ?? '')
    setLinkUrl(current?.url ?? 'https://')
    setLinkError('')
    setLinkForm(true)
  }
  function insertLink() {
    let parsed: URL
    try { parsed = new URL(linkUrl) } catch { setLinkError('Enter a valid HTTP or HTTPS URL.'); return }
    if (!['http:', 'https:'].includes(parsed.protocol) || !linkText.trim()) {
      setLinkError('Enter link text and a valid HTTP or HTTPS URL.')
      return
    }
    const escapedLabel = linkText.trim().replaceAll('\\', '\\\\').replaceAll(']', '\\]')
    const safeUrl = parsed.href.replaceAll('(', '%28').replaceAll(')', '%29')
    const value = `[${escapedLabel}](${safeUrl})`
    const field = input.current
    const start = linkRange?.start ?? field?.selectionStart ?? body.length
    const end = linkRange?.end ?? field?.selectionEnd ?? start
    const next = body.slice(0, start) + value + body.slice(end)
    setBody(next)
    requestAnimationFrame(() => {
      field?.focus()
      field?.setSelectionRange(start + value.length, start + value.length)
    })
    setLinkForm(false)
    setLinkText('')
    setLinkUrl('https://')
    setLinkError('')
    setLinkRange(null)
  }
  function insertTool(tool: CatalogTool, at: Anchor, token = '#' + tool.slug) {
    const suffix = body.slice(at.end)
    const space = !suffix || /^[\p{L}\p{N}#]/u.test(suffix) ? ' ' : ''
    const value = body.slice(0, at.start) + token + space + suffix
    const caret = at.start + token.length + space.length
    setBody(value); setAnchor(null); setCreateAnchor(null); setHighlight(-1)
    setTools(previous => previous.some(item => item.id === tool.id) ? previous : [...previous, tool])
    requestAnimationFrame(() => { input.current?.focus(); input.current?.setSelectionRange(caret, caret); setAnchor(null) })
  }
  function choose(index: number) {
    if (!anchor) return
    if (matches[index]) insertTool(matches[index].tool, anchor, matches[index].token)
    else if (allowCreate) { setCreateAnchor(anchor); setAnchor(null) }
  }
  function keyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.nativeEvent.isComposing || !anchor || !optionsCount) return
    if (event.key === 'Escape') { event.preventDefault(); setAnchor(null); return }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      setHighlight(current => event.key === 'ArrowDown' ? (current + 1) % optionsCount : (current <= 0 ? optionsCount - 1 : current - 1))
    } else if (event.key === 'Enter' && highlight >= 0) {
      event.preventDefault(); choose(highlight)
    }
  }
  async function save(event: FormEvent) {
    event.preventDefault()
    if (!canSave || locked.current || !title.trim() || !body.trim()) return
    locked.current = true
    setSaving(true); setError('')
    try {
      if (!id) createRequestId.current ??= crypto.randomUUID()
      const practice = await saveMentionPractice({ id, request_id: id ? undefined : createRequestId.current ?? undefined, title, body, image_path: image, source_url: original?.source_url,
        significant, install_overrides: overrides, mentions: mentions.map(({ tool_id, token, install_command, notes }) => ({ tool_id, token, install_command, notes })) })
      navigate('/practice/' + practice.id)
    } catch (cause) { setError(describeSaveError(cause)) }
    finally { locked.current = false; setSaving(false) }
  }

  return <main className="page writing-page"><div className="mention-composer writing-canvas">
    <header className="writing-heading"><Link to={id ? '/practice/'+id : '/'} aria-label="Back">←</Link><h1>{id ? 'Edit practice' : 'New practice'}</h1></header>
    {error && <p role="alert" className="error">{error}</p>}
    {!ready && !error && <p role="status">Loading…</p>}
    {ready && <form onSubmit={save}>
      <fieldset disabled={saving || Boolean(createAnchor)}>
        <section className="writing-sheet"><label className="writing-label" htmlFor="practice-title">Title</label>
        <textarea id="practice-title" rows={1} placeholder="Give your practice a title" onKeyDown={event => { if (event.key === 'Enter' && !event.nativeEvent.isComposing) { event.preventDefault(); input.current?.focus() } }} required maxLength={500} value={title} onChange={event => setTitle(event.target.value.replace(/[\r\n]+/g, ' '))} />
        <label className="writing-label" htmlFor="practice-body">Key message</label>
        <div className="mention-input-wrap" onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setAnchor(null) }}>
          <nav className="practice-element-toolbar" aria-label="Insert content">
            <button type="button" onClick={insertToolTrigger}>Tool</button>
            <button type="button" onClick={() => insertText('“prompt”', 1)}>Prompt</button>
            <button type="button" onClick={() => insertText('`command`', 1)}>CLI</button>
            <button type="button" aria-expanded={linkForm} onClick={toggleLinkForm}>Link</button>
          </nav>
          {linkForm && <div className="practice-link-form" role="group" aria-label="Insert or edit link">
            <label>Link text<input value={linkText} onChange={event => setLinkText(event.target.value)} required /></label>
            <label>URL<input type="url" value={linkUrl} onChange={event => setLinkUrl(event.target.value)} required placeholder="https://example.com" /></label>
            {linkError && <p role="alert">{linkError}</p>}
            <button type="button" onClick={insertLink}>{linkRange ? 'Update link' : 'Insert link'}</button>
          </div>}
          <textarea id="practice-body" ref={input} rows={3} placeholder="What do you do, and how does it help?" required maxLength={150000} value={body}
            aria-describedby="mention-help" aria-autocomplete="list" aria-controls={anchor ? 'mention-choices' : undefined}
            aria-activedescendant={anchor && highlight >= 0 ? 'mention-choice-'+highlight : undefined}
            onChange={event => {setBody(event.target.value); showCompletions(event.target.value, event.target.selectionStart)}}
            onClick={event => showCompletions(body, event.currentTarget.selectionStart)}
            onKeyUp={event => {if (['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) showCompletions(body, event.currentTarget.selectionStart)}}
            onKeyDown={keyDown} />
          {anchor && optionsCount > 0 && <div className="mention-menu" id="mention-choices" role="listbox" style={{ top: suggestionTop }} aria-label="Tool suggestions">
            {matches.map((item, index) => <button key={item.token} type="button" role="option" id={'mention-choice-'+index}
              aria-selected={index === highlight} onMouseDown={event => event.preventDefault()} onClick={() => choose(index)}>
              <strong>{item.label}</strong> <span>{item.description || item.token}</span>
            </button>)}
            {allowCreate && <button type="button" role="option" id={'mention-choice-'+matches.length}
              aria-selected={highlight === matches.length} onMouseDown={event => event.preventDefault()} onClick={() => choose(matches.length)}>
              Create tool “{anchor.query}”
            </button>}
          </div>}
        </div>
        {visibleLength > 500 && !longPost && <p className="practice-length-hint" role="status">{visibleLength} characters. Short posts are easier to scan. <button type="button" onClick={() => setLongPost(true)}>Keep writing</button></p>}
        {visibleLength > 0 && <span className="practice-length-count" aria-live="polite">{visibleLength} characters</span>}
        <p id="mention-help" className="muted">Mention <kbd>#tool</kbd> or <kbd>#tool::command</kbd> · Use <code>`code`</code> or “quoted prompts”</p></section>
        <details className="writing-install" open={Boolean(generated || hasOverride)}>
          <summary>Install commands</summary>
          <InstallOSPicker />
          <label htmlFor="practice-install-block">{osName} install block</label>
          <textarea id="practice-install-block" rows={Math.min(8, Math.max(2, (overrides[os] ?? generated).split('\n').length))} value={overrides[os] ?? generated}
            placeholder="Add an install command" spellCheck={false}
            onChange={event => setOverrides({ ...overrides, [os]: event.target.value })} />
          {hasOverride
            ? <button type="button" className="link-like" onClick={resetOverride}>Use generated commands</button>
            : <p className="muted">Generated from the tools in your message. Edit to customize for {osName}.</p>}
        </details>
        {body && <details className="composer-preview"><summary>Preview</summary>
          <h2>{title}</h2><p><PracticeText text={body} mentions={mentions} /></p>
          <InstallList mentions={mentions} title={title} overrides={overrides} />
        </details>}
        <details className="writing-attachment"><summary>{image ? 'Attached image' : 'Add an image'}</summary>
          {image && <><img className="practice-image" src={imageUrl(image) ?? ''} alt="Practice attachment" /><button type="button" onClick={() => setImage(null)}>Remove image</button></>}
          <input aria-label="Upload an image" type="file" accept="image/*" disabled={uploading} onChange={async event => {
            const file = event.target.files?.[0]
            if (!file) return
            setUploading(true); setError('')
            try { setImage(await uploadPracticeImage(file)) } catch (cause) { setError(describeSaveError(cause)) }
            finally { setUploading(false) }
          }} />
        </details>
        {original?.source_url && <a href={original.source_url} target="_blank" rel="noreferrer">Original source</a>}
        <LegacyPracticeNotes elements={legacy} />
        {id && <label><input type="checkbox" checked={significant} onChange={event => setSignificant(event.target.checked)} /> Show this update in the timeline</label>}
        <div className="composer-actions"><button className="primary" type="submit" disabled={!canSave}>{saving ? 'Saving…' : id ? 'Save changes' : 'Publish practice'}</button><Link to={id ? '/practice/'+id : '/'}>Cancel</Link></div>
      </fieldset>
    </form>}
    {createAnchor && <section aria-label="Create a mentioned tool"><ToolEditor initialName={createAnchor.query} onSaved={tool => insertTool(tool,createAnchor)} onCancel={() => setCreateAnchor(null)} /></section>}
    {ready && !id && !createAnchor && <details className="writing-import"><summary>Import a practice</summary><ImportForm /></details>}
  </div></main>
}
