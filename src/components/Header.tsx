import { Link, NavLink } from 'react-router-dom'

type Props = {
  theme: 'day' | 'night'
  onThemeChange: (theme: 'day' | 'night') => void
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
