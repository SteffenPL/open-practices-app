import { installOSLabels, useInstallOS, type InstallOS } from './lib/installCommands'
import { useState } from 'react'
import { HashRouter, Navigate, Route, Routes, useLocation, useSearchParams } from 'react-router-dom'
import { Header } from './components/Header'
import { TimelinePage } from './pages/TimelinePage'
import { PracticePage } from './pages/PracticePage'
import { PublicToolsPage, PublicToolPage } from './pages/PublicToolsPage'
import { NewPracticePage, NewToolPage } from './pages/CreatePages'
import { PublicSessionProvider } from './auth/PublicSessionProvider'
import { PracticesPrototype } from './pages/PracticesPrototype'

function Shell() {
  const location = useLocation()
  const [os, setOS] = useInstallOS()
  const [searchParams, setSearchParams] = useSearchParams()
  const [theme, setTheme] = useState<'day' | 'night'>(() => {
    try {
      return window.localStorage.getItem('open-practices-theme') === 'night' ? 'night' : 'day'
    } catch {
      return 'day'
    }
  })
  const changeTheme = (nextTheme: 'day' | 'night') => {
    setTheme(nextTheme)
    try {
      window.localStorage.setItem('open-practices-theme', nextTheme)
    } catch {
      // Theme remains usable if browser storage is unavailable.
    }
  }
  const searchQuery = searchParams.get('q') ?? ''
  const changeSearchQuery = (query: string) => {
    setSearchParams((previous) => {
      const next = new URLSearchParams(previous)
      if (query) next.set('q', query)
      else next.delete('q')
      return next
    }, { replace: true })
  }
  if (location.pathname === '/prototype/practices') {
    return import.meta.env.DEV
      ? <PracticesPrototype />
      : <Navigate to="/" replace />
  }
  return (
    <div className={`app-shell app-theme-${theme}`} data-color-mode={theme === 'night' ? 'dark' : 'light'}>
      <Header theme={theme} onThemeChange={changeTheme} />
      <Routes>
        <Route path="/" element={<TimelinePage searchQuery={searchQuery} onSearchChange={changeSearchQuery} />} />
        <Route path="/practice/:id" element={<PracticePage />} />
        <Route path="/tools" element={<PublicToolsPage />} />
        <Route path="/tools/new" element={<NewToolPage />} />
        <Route path="/tools/:id" element={<PublicToolPage />} />
        <Route path="/new" element={<NewPracticePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <footer className="install-preference">
        <label>Install commands for <select value={os} onChange={event => setOS(event.target.value as InstallOS)}>
          {Object.entries(installOSLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
      </footer>
    </div>
  )
}

export default function App() {
  return <PublicSessionProvider><HashRouter><Shell /></HashRouter></PublicSessionProvider>
}
