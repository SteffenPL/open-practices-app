import { useEffect, useRef } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'
import { useAppDataSource } from '../data/app-data-source'

function AccountMenu() {
  const { session } = usePublicSession()
  const details = useRef<HTMLDetailsElement>(null)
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

  if (!session?.signedIn) return null
  const displayName = session.displayName?.trim() || 'Profile'
  return <details className="account-dropdown" ref={details}>
    <summary className="account-trigger" aria-label={`Account profile menu, ${displayName}`}>
      <span className="account-avatar" aria-hidden="true">{session.avatarUrl ? <img src={session.avatarUrl} alt="" /> : session?.displayName?.trim().slice(0, 1).toUpperCase() || '◉'}</span>
      <span className="account-trigger-label">{displayName}</span>
      <span className="account-chevron" aria-hidden="true">⌄</span>
    </summary>
    <div className="account-panel">
      {session.profileId && <Link to={`/profile/${encodeURIComponent(session.profileId)}`}>View profile</Link>}
      <Link to="/settings">Settings</Link>
      <form method="post" action="/auth/logout"><button type="submit">Sign out</button></form>
    </div>
  </details>
}

export function Header(_props?: Record<string, never>) {
  const { session } = usePublicSession()
  const isPreview = useAppDataSource().mode === 'preview'
  const location = useLocation()
  const about = new URLSearchParams(location.search).get('about')
  const signInHref = about && /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(about)
    ? `/auth/google/start?about=${encodeURIComponent(about)}`
    : '/auth/google/start'
  return (
    <header className="site-header">
      <div className="site-header-inner">
        <Link to="/" className="brand" aria-label="Open Practices home">
          <span className="brand-mark" aria-hidden="true">op</span>
          <span className="brand-name">Open Practices</span>
        </Link>
        <IdeaField />
        <nav className="section-nav" aria-label="Open Practices">
          <NavLink to="/" end>Journal</NavLink>
          <NavLink to="/skills">Skills</NavLink>
          <NavLink to="/bundles">Bundles</NavLink>
          <NavLink to="/about">Why share</NavLink>
        </nav>
        <nav className="site-nav" aria-label="Account">
          {isPreview ? <><span className="site-login muted">Preview</span><NavLink className="site-login" to="/settings">Settings</NavLink></> : !session?.signedIn && <a className="site-login" href={session?.localLoginAvailable ? '/auth/local/sign-in' : signInHref}>{session?.localLoginAvailable ? 'Local sign in' : 'Sign in'}</a>}
          {!isPreview && session?.signedIn && <AccountMenu />}
        </nav>
      </div>
    </header>
  )
}

function IdeaField() {
  return <svg className="idea-field" viewBox="0 0 180 52" aria-hidden="true" focusable="false">
    <g className="idea-lines" fill="none" stroke="currentColor" strokeWidth=".8">
      <path d="M8 36 35 16 60 29 83 9 108 25 132 13 170 31" />
      <path d="m35 16 8 25 17-12 23-20 25 16 7 20 17-32 38 18" />
      <path d="M8 36 43 41 83 9 115 46 132 13" />
    </g>
    <g className="idea-points" fill="currentColor">
      <circle cx="8" cy="36" r="2"/><circle cx="35" cy="16" r="2.3"/><circle cx="43" cy="41" r="1.7"/>
      <circle cx="60" cy="29" r="2.6"/><circle cx="83" cy="9" r="2.4"/><circle cx="108" cy="25" r="2"/>
      <circle cx="115" cy="46" r="1.7"/><circle cx="132" cy="13" r="2.5"/><circle cx="170" cy="31" r="2"/>
    </g>
  </svg>
}
