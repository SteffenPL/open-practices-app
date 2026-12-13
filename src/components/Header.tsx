import { Inbox } from 'lucide-react'
import { Avatar } from './ui/avatar'
import { Button } from './ui/button'
import { useEffect, useRef } from 'react'
import { Link, NavLink, useLocation, useMatch } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'
import { useAppDataSource } from '../data/app-data-source'
import { useInboxStatus } from '../auth/useInboxStatus'
import { GlobalSearch } from './GlobalSearch'

function AccountMenu({ preview }: { preview: boolean }) {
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
  function closeMenu() {
    if (details.current) details.current.open = false
  }
  return <details className="account-dropdown" ref={details}>
    <summary className="account-trigger" aria-label={`Account profile menu, ${displayName}`}>
      <span className="account-avatar-indicator">
        <Avatar className="account-avatar" src={session.avatarUrl} name={session.displayName} />
      </span>
      <span className="account-trigger-label">{displayName}</span>
      <span className="account-chevron" aria-hidden="true">⌄</span>
    </summary>
    <div className="account-panel">
      {session.profileId && <Link to={`/profile/${encodeURIComponent(session.profileId)}`} onClick={closeMenu}>View profile</Link>}
      <Link to="/settings" onClick={closeMenu}>Settings</Link>
      {!preview && <form method="post" action="/auth/logout"><Button variant="outline" type="submit">Sign out</Button></form>}
    </div>
  </details>
}

export function Header(_props?: Record<string, never>) {
  const { session } = usePublicSession()
  const isPreview = useAppDataSource().mode === 'preview'
  const hasUnread = useInboxStatus()
  const location = useLocation()
  const onSettings = useMatch('/settings')
  const routeParams = new URLSearchParams(location.search)
  const about = routeParams.get('about')
  const signInHref = about && /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(about)
    ? `/auth/google/start?about=${encodeURIComponent(about)}`
    : location.pathname === '/inbox' ? '/auth/google/start?inbox=1' : '/auth/google/start'
  return (
    <header className="site-header">
      <div className="site-header-inner">
        <Link to="/" className="brand" aria-label="Open Practices home">
          <img className="brand-mark" src="/favicon.svg" alt="" aria-hidden="true" />
          <span className="brand-name">Open Practices</span>
        </Link>
        <nav className="section-nav" aria-label="Open Practices">
          <NavLink to="/" end>Feed</NavLink>
          <NavLink to="/practices">Practices</NavLink>
          <NavLink to="/skills">Skills</NavLink>
          <NavLink to="/bundles">Bundles</NavLink>
          <NavLink to="/about">Welcome</NavLink>
          <NavLink to="/api">API</NavLink>
        </nav>
        <GlobalSearch initialQuery={routeParams.get('q') || routeParams.get('url') || ''} />
        {(isPreview || session?.signedIn || !onSettings) && <nav className="site-nav" aria-label="Account">
          {isPreview ? <span className="site-login muted">Preview</span> : !session?.signedIn && <a className="site-login" href={signInHref}>Sign in</a>}
          {session?.signedIn && <NavLink className="inbox-nav-link" to="/inbox" title="Inbox" aria-label={hasUnread ? 'Inbox, unread activity' : 'Inbox'}>
            <Inbox size={21} aria-hidden="true" />
            {hasUnread && <span className="account-notification-dot" aria-hidden="true" />}
          </NavLink>}
          {session?.signedIn && <AccountMenu preview={isPreview} />}
        </nav>}
      </div>
    </header>
  )
}
