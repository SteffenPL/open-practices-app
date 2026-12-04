import { useEffect, useState } from 'react'
import { Link, NavLink } from 'react-router-dom'

type Props = {
  theme: 'day' | 'night'
  onThemeChange: (theme: 'day' | 'night') => void
}

type Session = { signedIn: boolean; loginAvailable: boolean }

function AccountControls() {
  const [session, setSession] = useState<Session | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    async function refresh() {
      try {
        const response = await fetch('/auth/session', { signal: controller.signal, cache: 'no-store' })
        if (response.ok) setSession(await response.json())
      } catch {
        // Public navigation also works while the session endpoint is unavailable.
      }
    }
    void refresh()
    window.addEventListener('focus', refresh)
    return () => {
      controller.abort()
      window.removeEventListener('focus', refresh)
    }
  }, [])
  if (session?.signedIn) return <form className="account-controls" method="post" action="/auth/logout">
    <span>Signed in</span><button type="submit">Sign out</button>
  </form>
  if (session?.loginAvailable) return <a href="/auth/google/start">Sign in with Google</a>
  return null
}

export function Header({ theme, onThemeChange }: Props) {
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
          <AccountControls />
        </nav>
        <nav className="site-nav" aria-label="Appearance">
          <div className="site-theme-switch" role="group" aria-label="Color theme">
            <button className={theme === 'day' ? 'is-active' : ''} aria-pressed={theme === 'day'} onClick={() => onThemeChange('day')}>Day</button>
            <button className={theme === 'night' ? 'is-active' : ''} aria-pressed={theme === 'night'} onClick={() => onThemeChange('night')}>Night</button>
          </div>
        </nav>
      </div>
    </header>
  )
}
