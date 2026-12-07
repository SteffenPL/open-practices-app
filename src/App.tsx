import { HashRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Header } from './components/Header'
import { TimelineFeed } from './pages/TimelineFeed'
import { PracticePage } from './pages/PracticePage'
import { PublicSessionProvider } from './auth/PublicSessionProvider'

function Shell() {
  return (
    <div className="app-shell">
      <Header />
      <Routes>
        <Route path="/" element={<TimelineFeed />} />
        <Route path="/practices/:id" element={<PracticePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  )
}

export default function App() {
  return <PublicSessionProvider><HashRouter><Shell /></HashRouter></PublicSessionProvider>
}
