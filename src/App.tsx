import { HashRouter, Navigate, Route, Routes } from 'react-router-dom'
import { useState } from 'react'
import { Header } from './components/Header'
import { TimelineFeed } from './pages/TimelineFeed'
import { PracticePage } from './pages/PracticePage'
import { PublicSessionProvider } from './auth/PublicSessionProvider'
import { PublicSessionContext } from './auth/public-session-context'
import { AppDataSourceProvider, apiDataSource, createPreviewDataSource } from './data/app-data-source'
import { AboutPage } from './pages/AboutPage'
import { ApiPage } from './pages/ApiPage'
import { ProfilePage } from './pages/ProfilePage'
import { ProfileSettingsPage } from './pages/ProfileSettingsPage'
import { SearchPage } from './pages/SearchPage'
import { ArtifactPageRoute } from './pages/ArtifactPage'
import { ArtifactDirectoryPage } from './pages/ArtifactDirectoryPage'
import { InboxPage } from './pages/InboxPage'
import { previewWriter } from './pages/feed-preview-fixtures'

function Shell() {
  return (
    <div className="app-shell">
      <Header />
      <Routes>
        <Route path="/" element={<TimelineFeed key="feed" />} />
        <Route path="/practices" element={<TimelineFeed key="practices" practicesOnly />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="/api" element={<ApiPage />} />
        <Route path="/search" element={<SearchPage />} />
        <Route path="/inbox" element={<InboxPage />} />
        <Route path="/skills" element={<ArtifactDirectoryPage key="skills" category="skill" />} />
        <Route path="/bundles" element={<ArtifactDirectoryPage key="bundles" category="bundle" />} />
        <Route path="/profile/:profileId" element={<ProfilePage />} />
        <Route path="/settings" element={<ProfileSettingsPage />} />
        <Route path="/practices/:id" element={<PracticePage />} />
        <Route path="/artifacts/:id" element={<ArtifactPageRoute />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  )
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
