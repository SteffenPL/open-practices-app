import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  base: '/',
  server: process.env.OPEN_PRACTICES_DEV_API === '1' ? {
    proxy: {
      '/api': 'http://127.0.0.1:3110',
      '/auth': 'http://127.0.0.1:3110',
    },
  } : undefined,
  optimizeDeps: {
    entries: ['index.html'],
  },
  test: {
    environment: 'jsdom',
  },
})
