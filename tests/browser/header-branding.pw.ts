import { expect, test } from '@playwright/test'

test('signed-out header uses the OP mark without overflowing a 320px viewport', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 })
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false } }))
  await page.route('**/api/profile/profile-test', route => route.fulfill({ json: { id: 'profile-test', displayName: 'Ada', githubHandle: null, pictureUrl: null } }))
  await page.route('**/api/profile/profile-test/activity', route => route.fulfill({ json: { items: [{
    type: 'practice', at: '2026-12-01T00:00:00Z', item: {
      id: 'practice-test', body: { root: { type: 'root', version: 1, children: [{ type: 'paragraph', children: [{ type: 'text', text: 'A small practice.' }] }] } },
      published_at: '2026-12-01T00:00:00Z', author: { id: 'profile-test', display_name: 'Ada' },
    },
  }] } }))
  await page.goto('/')

  const brand = page.getByRole('link', { name: 'Open Practices home' })
  await expect(brand.locator('img')).toHaveAttribute('src', '/favicon.svg')
  await expect(page.locator('.site-login')).toHaveText('Sign in')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)

  await page.goto('/#/profile/profile-test')
  await expect(page.getByText('A small practice.')).toBeVisible()
  await expect(page.locator('.profile-activity-label')).toHaveCount(0)
  await expect(page.getByText('Ada', { exact: true }).first()).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
})

test('theme follows system until changed and compact attribution wraps only when needed', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false } }))
  await page.route('**/api/feed', route => route.fulfill({ json: { items: [{
    id: 'response', published_at: '2026-12-07T12:00:00Z', parent_permalink: '/#/practices/original',
    author: { id: 'writer', display_name: 'Helper', is_bot: true, owner: { id: 'writer', display_name: 'Joichi Ito' } },
    body: { root: { children: [{ type: 'paragraph', children: [{ type: 'text', text: 'A compact reply' }] }] } },
  }] } }))
  await page.goto('/#/feed')
  await expect(page.locator('html')).toHaveCSS('color-scheme', 'dark')
  const owner = page.locator('.byline-owner')
  await expect(page.getByRole('link', { name: 'Helper (by Joichi Ito)' })).toBeVisible()
  await expect(page.locator('.content-kind-badge')).toHaveText('Practice')
  await expect(page.locator('.byline-time')).toHaveText(/^\d{4}-\d{2}-\d{2} \d{1,2}:\d{2} (AM|PM)$/)
  if (page.viewportSize()!.width > 420) await expect(owner).toContainText('(by Joichi Ito)')
  if (page.viewportSize()!.width > 760) {
    const name = await page.getByRole('link', { name: 'Helper (by Joichi Ito)' }).boundingBox()
    const label = await owner.boundingBox()
    expect(Math.abs(name!.y - label!.y)).toBeLessThan(6)
  }
  expect((await page.locator('.practice-parent-preview').boundingBox())!.height).toBeLessThan(36)
  await page.getByRole('button', { name: 'Switch to light theme' }).click()
  await page.reload()
  await expect(page.locator('html')).toHaveCSS('color-scheme', 'light')
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await expect(page.locator('html')).toHaveCSS('color-scheme', 'dark')
})

test('narrow owner byline keeps the author and owner actions visible beside long agent use', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 })
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer', loginAvailable: true } }))
  await page.route('**/api/feed', route => route.fulfill({ json: { items: [{
    id: 'owned-practice', published_at: '2026-12-07T12:00:00Z', updated_at: '2026-12-07T12:00:00Z',
    permalink: '/practices/owned-practice', kind: 'practice', body: { root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text: 'An owned practice.' }] }] } },
    author: { id: 'writer', display_name: 'Writer', is_bot: true, owner: { id: 'writer', display_name: 'Original owner name' } },
    editor: { id: 'editor', display_name: 'Editor Person' },
    agents: ['claude', 'claudecode', 'claudeduet', 'codex', 'openaidots', 'hermesagent', 'openclaw', 'grokbot', 'openbot', 't3', 'cline', 'cursor', 'opencode', 'githubcopilot', 'geminicli'],
  }], has_more: false } }))
  await page.goto('/#/feed')
  await expect(page.getByText('An owned practice.')).toBeVisible()
  const byline = page.locator('.practice-byline')
  await expect(byline.getByRole('link', { name: 'Writer (by Original owner name)' })).toBeVisible()
  await expect(byline.getByRole('link', { name: 'Edited by Editor Person' })).toBeVisible()
  await expect(byline.locator('.edited-by .practice-avatar')).toBeVisible()
  await expect(byline.getByRole('button', { name: 'Edit' })).toBeVisible()
  await expect(byline.getByRole('button', { name: 'Delete' })).toBeVisible()
  for (const width of [320, 500]) {
    await page.setViewportSize({ width, height: 800 })
    const badge = await byline.locator('.content-kind-badge').boundingBox()
    const time = await byline.locator('.byline-time').boundingBox()
    expect(Math.abs(badge!.y - time!.y)).toBeLessThan(2)
    await expect(byline.getByRole('button', { name: 'Edit' })).toBeVisible()
    await expect(byline.getByRole('button', { name: 'Delete' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
})
