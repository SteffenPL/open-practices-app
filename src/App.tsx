import { HashRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Header } from './components/Header'
import { TimelineFeed } from './pages/TimelineFeed'
import { PracticePage } from './pages/PracticePage'
import { PublicSessionProvider } from './auth/PublicSessionProvider'
import { AboutPage } from './pages/AboutPage'
import { ProfilePage } from './pages/ProfilePage'
import { ProfileSettingsPage } from './pages/ProfileSettingsPage'
import { SearchPage } from './pages/SearchPage'
import { ThemePreviewPage } from './pages/ThemePreviewPage'

function Shell() {
  return (
    <div className="app-shell">
      <Header />
      <Routes>
        {import.meta.env.DEV && <Route path="/__theme" element={<ThemePreviewPage />} />}
        <Route path="/" element={<TimelineFeed />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="/search" element={<SearchPage />} />
        <Route path="/profile/:profileId" element={<ProfilePage />} />
        <Route path="/settings" element={<ProfileSettingsPage />} />
        <Route path="/practices/:id" element={<PracticePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  )
}

export default function App() {
  return <PublicSessionProvider><HashRouter><Shell /></HashRouter></PublicSessionProvider>
}
