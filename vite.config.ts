import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  base: '/',
  build: {
    rolldownOptions: {
      input: ['index.html', 'src/public-search.js'],
      output: {
        entryFileNames: chunk => chunk.name === 'public-search' ? 'src/public-search.js' : 'assets/[name]-[hash].js',
        codeSplitting: { groups: [
          { name: 'lexical', test: /node_modules\/(?:@lexical\/|lexical\/)/ },
          { name: 'react', test: /node_modules\/(?:react|react-dom|scheduler)\// },
        ] },
      },
    },
  },
  server: process.env.VITE_API_PORT || process.env.OPEN_PRACTICES_DEV_API === '1' ? {
    proxy: {
      '/api': `http://127.0.0.1:${process.env.VITE_API_PORT || process.env.PORT || '3110'}`,
      '/auth': `http://127.0.0.1:${process.env.VITE_API_PORT || process.env.PORT || '3110'}`,
      '/artifacts': `http://127.0.0.1:${process.env.VITE_API_PORT || process.env.PORT || '3110'}`,
      '/u': `http://127.0.0.1:${process.env.VITE_API_PORT || process.env.PORT || '3110'}`,
    },
  } : undefined,
  optimizeDeps: {
    entries: ['index.html'],
  },
  test: {
    environment: 'jsdom',
  },
})
