import { installOSLabels, useInstallOS, type InstallOS } from './lib/installCommands'
import { HashRouter, Navigate, Route, Routes, useSearchParams } from 'react-router-dom'
import { Header } from './components/Header'
import { TimelinePage } from './pages/TimelinePage'
import { PracticePage } from './pages/PracticePage'
import { PublicToolsPage, PublicToolPage } from './pages/PublicToolsPage'
import { NewPracticePage, NewToolPage } from './pages/CreatePages'
import { PublicSessionProvider } from './auth/PublicSessionProvider'

function Shell() {
  const [os, setOS] = useInstallOS()
  const [searchParams, setSearchParams] = useSearchParams()
  const searchQuery = searchParams.get('q') ?? ''
  const changeSearchQuery = (query: string) => {
    setSearchParams((previous) => {
      const next = new URLSearchParams(previous)
      if (query) next.set('q', query)
      else next.delete('q')
      return next
    }, { replace: true })
  }
  return (
    <div className="app-shell">
      <Header />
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
