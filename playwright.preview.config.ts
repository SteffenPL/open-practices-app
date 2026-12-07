import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests/browser',
  testMatch: '**/*.preview.pw.ts',
  use: { baseURL: 'http://127.0.0.1:4190', browserName: 'chromium' },
  projects: [
    { name: 'preview-desktop', use: { viewport: { width: 1280, height: 800 } } },
    { name: 'preview-phone', use: { viewport: { width: 360, height: 800 } } },
  ],
  webServer: {
    command: 'npm run dev:preview -- --port 4190 --strictPort',
    url: 'http://127.0.0.1:4190',
  },
})
