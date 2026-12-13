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
  const owner = page.locator('.bot-owner')
  await expect(owner).toContainText('Bot · owned by Joichi Ito')
  if (page.viewportSize()!.width > 760) {
    const name = await page.getByRole('link', { name: 'Helper' }).boundingBox()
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
