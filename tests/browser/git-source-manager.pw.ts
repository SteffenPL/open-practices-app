import { expect, test } from '@playwright/test'

test('profile owner previews a repository, chooses publications, adds a free-form Bundle, then syncs', async ({ page }) => {
  const seenHeaders: string[] = []
  let syncCount = 0
  const connection = {
    id: 'source-1', sourceUrl: 'https://github.com/ada/practices', branch: 'main', sha: 'a123456789',
    lastSync: '2026-12-15T00:00:00Z', error: null, autoPublish: false,
    items: [{ key: 'review', kind: 'skill', path: 'skills/review', title: 'Review', artifactId: 'artifact-review' }],
  }
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer', displayName: 'Writer' } }))
  await page.route('**/api/profile/writer', route => route.fulfill({ json: { id: 'writer', displayName: 'Writer', githubHandle: 'ada', pictureUrl: null } }))
  await page.route('**/api/profile/writer/artifacts', route => route.fulfill({ json: { items: [] } }))
  await page.route('**/api/git-sources**', async route => {
    const request = route.request()
    if (request.method() !== 'GET') seenHeaders.push(request.headers()['x-open-practices'] || '')
    const url = new URL(request.url())
    if (url.pathname.endsWith('/preview')) return route.fulfill({ json: { branch: 'main', sha: 'a123456789', items: [
      { key: 'review', kind: 'skill', path: 'skills/review', title: 'Review', description: 'Use for reviews.' },
      { key: 'internal', kind: 'skill', path: '.agents/skills/internal', title: 'Internal tool' },
    ], manifest: false } })
    if (request.method() === 'GET') return route.fulfill({ json: { items: [] } })
    if (url.pathname.endsWith('/sync')) {
      syncCount += 1
      return route.fulfill({ json: { ...connection, sha: `b${syncCount}23456789` } })
    }
    if (request.method() === 'POST') {
      const body = request.postDataJSON()
      expect(body.selection).toEqual([{ key: 'review', kind: 'skill', path: 'skills/review' }, { key: 'bundle:tooling/setup', kind: 'bundle', path: 'tooling/setup' }])
      expect(body.autoPublish).toBe(false)
      expect(body.previewSha).toBe('a123456789')
      return route.fulfill({ status: 201, json: connection })
    }
    return route.fulfill({ json: { deleted: true } })
  })

  await page.goto('/#/profile/writer')
  await page.getByRole('tab', { name: 'Skills' }).click()
  await page.getByRole('button', { name: 'Manage Skills and Bundles from GitHub' }).click()
  await page.getByLabel('Public GitHub repository or folder URL').fill('https://github.com/ada/practices')
  await page.getByRole('button', { name: 'Preview' }).click()
  await expect(page.getByText('Internal tool')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Connect repository' })).toBeDisabled()
  await page.locator('.git-source-choice').filter({ hasText: 'Review' }).locator('input').check()
  await page.getByLabel('Add a Bundle from another folder (optional)').fill('tooling/setup')
  await page.getByRole('button', { name: 'Connect repository' }).click()
  await expect(page.getByRole('link', { name: 'Review' })).toHaveAttribute('href', '#/artifacts/artifact-review')
  expect(seenHeaders).toEqual(['1', '1'])
  await page.getByRole('button', { name: 'Sync now' }).click()
  await expect(page.getByText(/b123456/)).toBeVisible()
  await expect.poll(() => syncCount).toBe(1)
  expect(seenHeaders).toEqual(['1', '1', '1'])
})
