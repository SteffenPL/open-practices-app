import { useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'
import { googleSignInHref } from '../auth/sessionLinks'

type Kind = 'practice' | 'tool'

function SignInPrompt({ kind }: { kind: Kind }) {
  const { session } = usePublicSession()
  const label = kind === 'practice' ? 'practice' : 'tool'
  return <main className="page create-page"><section className="card create-card">
    <Link className="create-back" to={kind === 'practice' ? '/' : '/tools'}>← Back</Link>
    <h1>Sign in to create a {label}</h1>
    <p>Sign in with Google to publish and continue to your new {label}.</p>
    {session?.loginAvailable !== false
      ? <a className="primary-as-link" href={googleSignInHref(kind)}>Sign in with Google</a>
      : <p className="muted">Sign-in is unavailable right now.</p>}
  </section></main>
}

function CreateForm({ kind }: { kind: Kind }) {
  const { session, loading } = usePublicSession()
  const navigate = useNavigate()
  const [body, setBody] = useState('')
  const [showFormat, setShowFormat] = useState(false)
  const bodyInput = useRef<HTMLTextAreaElement>(null)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  if (loading) return <main className="page create-page"><p role="status">Checking sign-in…</p></main>
  if (!session?.signedIn) return <SignInPrompt kind={kind} />

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    setError('')
    const payload = kind === 'practice' ? { body: body.trim() } : {
      name: name.trim(), description: description.trim(), url: url.trim(),
    }
    if (kind === 'practice' && !payload.body) {
      setError('Write something to share.')
      return
    }
    if (kind === 'tool' && (!payload.name || !payload.description || !/^https?:\/\//i.test(payload.url))) {
      setError('Enter a name, description, and an HTTP or HTTPS URL.')
      return
    }
    setBusy(true)
    try {
      const response = await fetch(kind === 'practice' ? '/api/practices' : '/api/tools', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Open-Practices': '1' },
        body: JSON.stringify(payload),
      })
      if (!response.ok) {
        const result = await response.json().catch(() => null) as { error?: string } | null
        throw new Error(result?.error || `Could not create ${kind} (${response.status}).`)
      }
      const result = await response.json() as { id: string }
      navigate(kind === 'practice' ? `/practice/${encodeURIComponent(result.id)}` : `/tools/${encodeURIComponent(result.id)}`)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : `Could not create ${kind}.`)
      setBusy(false)
    }
  }

  function format(prefix: string, suffix = prefix, placeholder = 'text') {
    const input = bodyInput.current
    if (!input) return
    const start = input.selectionStart
    const end = input.selectionEnd
    const selected = body.slice(start, end)
    const content = selected || placeholder
    const inserted = `${prefix}${content}${suffix}`
    const next = `${body.slice(0, start)}${inserted}${body.slice(end)}`
    setBody(next)
    requestAnimationFrame(() => {
      input.focus()
      input.setSelectionRange(start + prefix.length, start + prefix.length + content.length)
    })
  }

  const isPractice = kind === 'practice'
  return <main className="page create-page"><section className="card create-card">
    <Link className="create-back" to={isPractice ? '/' : '/tools'}>← {isPractice ? 'Practices' : 'Tools'}</Link>
    <h1>New {kind}</h1>
    <p className="muted">You’re signed in as {session.displayName || 'a contributor'}.</p>
    <form className="create-form" onSubmit={event => void submit(event)}>
      {isPractice ? <>
        <div className="share-composer">
          <div className="share-composer-tools">
            <button type="button" aria-expanded={showFormat} aria-label="Toggle formatting" onClick={() => setShowFormat(value => !value)}>Aa</button>
            <span>Share a practice</span>
          </div>
          {showFormat && <div className="format-bar" aria-label="Formatting shortcuts"><button type="button" aria-label="Bold" onClick={() => format('**')}><b>B</b></button><button type="button" aria-label="Italic" onClick={() => format('*')}><i>I</i></button><button type="button" aria-label="Inline code" onClick={() => format('`')}>{'<>'}</button><button type="button" aria-label="Bulleted list" onClick={() => format('- ', '', 'item')}>List</button><button type="button" aria-label="Code block" onClick={() => format('```\n', '\n```', 'code')}>Code block</button></div>}
          <textarea ref={bodyInput} id="practice-body" name="body" aria-label="Practice" placeholder="What have you been practicing?" value={body} onChange={event => setBody(event.target.value)} required rows={7} />
          <label className="composer-hint" htmlFor="practice-body">A useful setup, workflow, or thing you learned.</label>
        </div>
      </> : <>
        <label htmlFor="tool-name">Tool name</label>
        <input id="tool-name" name="name" value={name} onChange={event => setName(event.target.value)} required maxLength={120} />
        <label htmlFor="tool-description">Description</label>
        <textarea id="tool-description" name="description" value={description} onChange={event => setDescription(event.target.value)} required rows={4} />
        <label htmlFor="tool-url">Website or repository URL</label>
        <input id="tool-url" name="url" type="url" pattern="https?://.+" maxLength={2048} value={url} onChange={event => setUrl(event.target.value)} required placeholder="https://example.com" />
      </>}
      {error && <p role="alert" className="error">{error}</p>}
      <div className="create-actions"><button type="submit" className="primary" disabled={busy}>{busy ? 'Publishing…' : `Publish ${kind}`}</button><Link to={isPractice ? '/' : '/tools'}>Cancel</Link></div>
    </form>
  </section></main>
}

export function NewPracticePage() {
  return <CreateForm kind="practice" />
}

export function NewToolPage() {
  return <CreateForm kind="tool" />
}
