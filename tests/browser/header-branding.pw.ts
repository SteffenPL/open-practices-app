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
