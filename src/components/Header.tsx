import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'

type Props = {
  theme: 'day' | 'night'
  onThemeChange: (theme: 'day' | 'night') => void
}

function AccountMenu() {
  const { session, setDisplayName } = usePublicSession()
  const details = useRef<HTMLDetailsElement>(null)
  const [name, setName] = useState('')
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  useEffect(() => setName(session?.displayName ?? ''), [session?.displayName])
  useEffect(() => {
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === 'Escape' && details.current?.open) {
        details.current.open = false
        details.current.querySelector('summary')?.focus()
      }
    }
    function closeOutside(event: MouseEvent) {
      if (details.current?.open && event.target instanceof Node && !details.current.contains(event.target)) details.current.open = false
    }
    document.addEventListener('keydown', closeOnEscape)
    document.addEventListener('mousedown', closeOutside)
    return () => {
      document.removeEventListener('keydown', closeOnEscape)
      document.removeEventListener('mousedown', closeOutside)
    }
  }, [])

  async function saveName(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const displayName = name.trim()
    if (saving) return
    if (!displayName) {
      setMessage('Enter a display name.')
      return
    }
    setSaving(true)
    setMessage('')
    try {
      const response = await fetch('/api/profile', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Open-Practices': '1' },
        body: JSON.stringify({ displayName }),
      })
      if (!response.ok) throw new Error(`Could not save profile (${response.status}).`)
      const result = await response.json() as { displayName: string }
      setDisplayName(result.displayName)
      setName(result.displayName)
      setMessage('Name saved.')
    } catch (cause) {
      setMessage(cause instanceof Error ? cause.message : 'Could not save profile.')
    } finally {
      setSaving(false)
    }
  }

  if (!session?.signedIn) return null
  const displayName = session.displayName?.trim() || 'Profile'
  return <details className="account-dropdown" ref={details}>
    <summary className="account-trigger" aria-label={`Account profile menu, ${displayName}`}>
      <span className="account-avatar" aria-hidden="true">{session?.displayName?.trim().slice(0, 1).toUpperCase() || '◉'}</span>
      <span className="account-trigger-label">{displayName}</span>
      <span className="account-chevron" aria-hidden="true">⌄</span>
    </summary>
    <div className="account-panel">
      <h2>Profile</h2>
      <form onSubmit={event => void saveName(event)}>
        <label htmlFor="profile-display-name">Display name</label>
        <input id="profile-display-name" name="displayName" value={name} onChange={event => setName(event.target.value)} required maxLength={80} />
        <button className="primary" type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save name'}</button>
        {message && <p role={message === 'Name saved.' ? 'status' : 'alert'}>{message}</p>}
      </form>
      <form method="post" action="/auth/logout"><button type="submit">Sign out</button></form>
    </div>
  </details>
}

export function Header({ theme, onThemeChange }: Props) {
  const { session } = usePublicSession()
  return (
    <header className="site-header">
      <div className="site-header-inner">
        <Link to="/" className="brand" aria-label="Open Practices home">
          <span className="brand-mark" aria-hidden="true">OP</span>
          <span className="brand-name">Open Practices</span>
        </Link>
        <nav className="section-nav" aria-label="Explore Open Practices">
          <NavLink to="/" end>Practices</NavLink>
          <NavLink to="/tools">Tools</NavLink>
          <Link to="/new">New practice</Link>
          <Link to="/tools/new">New tool</Link>
        </nav>
        <nav className="site-nav" aria-label="Appearance and account">
          <div className="site-theme-switch" role="group" aria-label="Color theme">
            <button className={theme === 'day' ? 'is-active' : ''} aria-pressed={theme === 'day'} onClick={() => onThemeChange('day')}>Day</button>
            <button className={theme === 'night' ? 'is-active' : ''} aria-pressed={theme === 'night'} onClick={() => onThemeChange('night')}>Night</button>
          </div>
          {!session?.signedIn && <a className="site-login" href="/auth/google/start">Sign in</a>}
          {session?.signedIn && <AccountMenu />}
        </nav>
      </div>
    </header>
  )
}
