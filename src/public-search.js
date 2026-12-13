import '@vitejs/plugin-react/preamble'
import { AgentIcons } from './components/Agents'
import { PublicSessionProvider } from './auth/PublicSessionProvider'
import { InboxDropdown } from './components/InboxDropdown'
import { ThemeToggle } from './components/ThemeToggle'
import { ArtifactMetadata } from './components/ArtifactMetadata'
import { createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { GlobalSearch } from './components/GlobalSearch'

const mount = document.getElementById('public-search')
if (mount) createRoot(mount).render(createElement(GlobalSearch))

document.querySelectorAll('[data-agents]').forEach(element => {
  createRoot(element).render(createElement(AgentIcons, { agents: JSON.parse(element.dataset.agents) }))
})

const controls = document.getElementById('public-controls')
if (controls) createRoot(controls).render(createElement(PublicSessionProvider, null,
  createElement(ThemeToggle), createElement(InboxDropdown)))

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
