import { HashRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Header } from './components/Header'
import { TimelineFeed } from './pages/TimelineFeed'
import { PublicSessionProvider } from './auth/PublicSessionProvider'
import { AboutPage } from './pages/AboutPage'

function Shell() {
  return (
    <div className="app-shell">
      <Header />
      <Routes>
        <Route path="/" element={<TimelineFeed />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  )
}

export default function App() {
  return <PublicSessionProvider><HashRouter><Shell /></HashRouter></PublicSessionProvider>
}
