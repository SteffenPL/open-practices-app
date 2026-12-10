import '@vitejs/plugin-react/preamble'
import { ArtifactMetadata } from './components/ArtifactMetadata'
import { createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { GlobalSearch } from './components/GlobalSearch'

const mount = document.getElementById('public-search')
if (mount) createRoot(mount).render(createElement(GlobalSearch))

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
