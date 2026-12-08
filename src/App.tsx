import { HashRouter, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import { useContext, useEffect, useState } from 'react'
import { Header } from './components/Header'
import { TimelineFeed } from './pages/TimelineFeed'
import { PracticePage } from './pages/PracticePage'
import { PublicSessionProvider } from './auth/PublicSessionProvider'
import { PublicSessionContext } from './auth/public-session-context'
import { AppDataSourceProvider, apiDataSource, createPreviewDataSource } from './data/app-data-source'
import { AboutPage } from './pages/AboutPage'
import { ProfilePage } from './pages/ProfilePage'
import { ProfileSettingsPage } from './pages/ProfileSettingsPage'
import { SearchPage } from './pages/SearchPage'
import { previewWriter } from './pages/feed-preview-fixtures'
import { ArtifactLibrary, ArtifactPage } from './pages/ArtifactLibrary'
import { clearAtprotoOAuthState, finishAtprotoLink, getAtprotoOAuthState, getAtprotoSession, isAtprotoLinkState, syncAtprotoOutbox } from './atproto/client'

function Shell() {
  return (
    <div className="app-shell">
      <Header />
      <AtprotoBootstrap />
      <Routes>
        <Route path="/" element={<TimelineFeed />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="/search" element={<SearchPage />} />
        <Route path="/skills" element={<ArtifactLibrary category="skill" />} />
        <Route path="/bundles" element={<ArtifactLibrary category="bundle" />} />
        <Route path="/artifacts/:id" element={<ArtifactPage />} />
        <Route path="/profile/:profileId" element={<ProfilePage />} />
        <Route path="/settings" element={<ProfileSettingsPage />} />
        <Route path="/practices/:id" element={<PracticePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  )
}

function AtprotoBootstrap() {
  const navigate = useNavigate()
  const { session, loading } = useContext(PublicSessionContext)!
  useEffect(() => {
    if (loading || !session?.signedIn) return
    let active = true
    void (async () => {
      if (isAtprotoLinkState(getAtprotoOAuthState())) {
        clearAtprotoOAuthState()
        try {
          await finishAtprotoLink()
          if (active) navigate('/settings?atproto=connected', { replace:true })
        } catch {
          if (active) navigate('/settings?atprotoError=verify', { replace:true })
          return
        }
      }
      const atSession = getAtprotoSession()
      if (atSession) void syncAtprotoOutbox()
    })()
    return () => { active = false }
  }, [loading, navigate, session?.signedIn, session?.profileId])
  useEffect(() => {
    if (loading || !session?.signedIn) return
    const sync = () => { if (getAtprotoSession()) void syncAtprotoOutbox() }
    window.addEventListener('open-practices:atproto-sync', sync)
    return () => window.removeEventListener('open-practices:atproto-sync', sync)
  }, [loading, session?.signedIn])
  return null
}

function SessionShell() {
  if (import.meta.env.DEV && import.meta.env.VITE_PREVIEW_MODE === '1') {
    return <PreviewSessionShell />
  }
  return <AppDataSourceProvider source={apiDataSource}><PublicSessionProvider><Shell /></PublicSessionProvider></AppDataSourceProvider>
}

function PreviewSessionShell() {
  const [previewDataSource] = useState(createPreviewDataSource)
  return <AppDataSourceProvider source={previewDataSource}><PublicSessionContext.Provider value={{ session: { signedIn: true, loginAvailable: false, displayName: previewWriter.display_name, profileId: previewWriter.id }, loading: false, refresh: async () => {} }}><Shell /></PublicSessionContext.Provider></AppDataSourceProvider>
}

export default function App() {
  return <HashRouter><SessionShell /></HashRouter>
}
