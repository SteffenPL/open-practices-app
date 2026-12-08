import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/source-sans-3/wght.css'
import './index.css'
import App from './App.tsx'
import { initializeAtproto } from './atproto/client'

const root = createRoot(document.getElementById('root')!)
root.render(<p className="startup-status" role="status">Opening Open Practices…</p>)
void initializeAtproto().finally(() => root.render(
  <StrictMode>
    <App />
  </StrictMode>,
))
