import { Moon, Sun } from 'lucide-react'
import { useSyncExternalStore } from 'react'

function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange)
  observer.observe(document.documentElement, { attributeFilter: ['class'] })
  return () => observer.disconnect()
}

export function ThemeToggle() {
  const dark = useSyncExternalStore(subscribe, () => document.documentElement.classList.contains('dark'))
  const label = dark ? 'Switch to light theme' : 'Switch to dark theme'
  function toggle() {
    document.documentElement.classList.toggle('dark', !dark)
    try { localStorage.setItem('open-practices-theme', dark ? 'light' : 'dark') } catch { /* Use this tab only. */ }
  }
  return <button className="header-icon" data-slot="theme-toggle" type="button" onClick={toggle} title={label} aria-label={label}>
    {dark ? <Sun size={19} aria-hidden="true" /> : <Moon size={19} aria-hidden="true" />}
  </button>
}
