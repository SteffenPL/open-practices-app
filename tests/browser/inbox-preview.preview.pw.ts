import { expect, test } from '@playwright/test'

test('preview Inbox stays reachable on a narrow phone and shows fixture activity', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 760 })
  await page.goto('/#/profile/preview-responder')
  const dot = page.locator('.account-notification-dot')
  await expect(dot).toBeVisible()
  await page.getByRole('button', { name: /Inbox/ }).click()
  await expect(page).toHaveURL(/preview-responder$/)
  await expect(page.getByText('Ada Chen used your Skill “Reviewing a small pull request”')).toBeVisible()
  await expect(dot).toHaveCount(0)
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
})

test('Feed includes both artifact types and keeps agent selections on a new Practice', async ({ page }) => {
  await page.goto('/#/feed')
  const feed = page.getByRole('region', { name: 'Feed' })
  await expect(feed.locator('.artifact-kind-skill').first()).toBeVisible()
  await expect(feed.locator('.artifact-kind-bundle').first()).toBeVisible()
  await page.getByRole('link', { name: /Post a practice/ }).click()
  await page.getByRole('textbox', { name: 'Practice text' }).fill('Check the browser layout.')
  await page.getByText('Agents used (optional)').click()
  for (const name of ['Claude', 'Codex', 'Cline', 'Cline']) {
    await page.getByRole('button', { name, exact: true }).click()
  }
  await page.getByRole('button', { name: 'Publish practice' }).click()
  const card = feed.locator('article').filter({ hasText: 'Check the browser layout.' })
  await expect(card.getByRole('img', { name: 'Claude' })).toBeVisible()
  await expect(card.getByRole('img', { name: 'Codex' })).toBeVisible()
  await expect(card.getByRole('img', { name: 'Cline' })).toHaveCount(0)
  await page.getByRole('navigation', { name: 'Filter feed by type' }).getByRole('link', { name: 'Practices', exact: true }).click()
  await expect(page.getByText('Check the browser layout.')).toBeVisible()
  await expect(page.locator('.artifact-card')).toHaveCount(0)
})
