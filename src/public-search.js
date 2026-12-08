import '@vitejs/plugin-react/preamble'
import { createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { GlobalSearch } from './components/GlobalSearch'

const mount = document.getElementById('public-search')
if (mount) createRoot(mount).render(createElement(GlobalSearch))
