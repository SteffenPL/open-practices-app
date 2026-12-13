import '@vitejs/plugin-react/preamble'
import { AgentIcons } from './components/Agents'
import { Inbox } from 'lucide-react'
import { ArtifactMetadata } from './components/ArtifactMetadata'
import { createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { GlobalSearch } from './components/GlobalSearch'

const mount = document.getElementById('public-search')
if (mount) createRoot(mount).render(createElement(GlobalSearch))

document.querySelectorAll('[data-agents]').forEach(element => {
  createRoot(element).render(createElement(AgentIcons, { agents: JSON.parse(element.dataset.agents) }))
})

const inboxLink = document.getElementById('public-inbox')
if (inboxLink) {
  fetch('/auth/session', { cache: 'no-store', headers: { Accept: 'application/json' } })
    .then(response => response.ok ? response.json() : null)
    .then(async session => {
      if (!session?.signedIn) return
      createRoot(inboxLink).render(createElement(Inbox, { size: 21, 'aria-hidden': true }))
      inboxLink.hidden = false
      const response = await fetch('/api/profile/inbox-status', { cache: 'no-store' })
      if (response.ok && (await response.json()).hasUnread) {
        inboxLink.classList.add('unread')
        inboxLink.setAttribute('aria-label', 'Inbox, unread activity')
      }
    })
    .catch(() => {})
}

document.querySelectorAll('[data-artifact-metadata]').forEach(element => {
  const { category, permalink, shortPath, sourceUrl } = element.dataset
  const root = createRoot(element)
  const render = () => root.render(createElement(ArtifactMetadata, {
    key: [category, permalink, shortPath, sourceUrl, element.dataset.hasReaderDescription, element.dataset.isCollection].join('|'),
    category, permalink, shortPath, sourceUrl, owner: element.dataset.owner === 'true',
    hasReaderDescription: element.dataset.hasReaderDescription === 'true',
    isDetail: element.dataset.isCollection !== 'true',
  }))
  element.addEventListener('artifact-owner', render)
  render()
})
