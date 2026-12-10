import { expect, test } from '@playwright/test'

test('preview Inbox stays reachable on a narrow phone and shows fixture activity', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 760 })
  await page.goto('/#/profile/preview-responder')
  const dot = page.locator('.account-notification-dot')
  await expect(dot).toBeVisible()
  await page.locator('summary.account-trigger').click()
  await page.getByRole('link', { name: 'Inbox', exact: true }).click()
  await expect(page).toHaveURL(/inbox$/)
  await expect(page.getByText('Ada Chen used your Skill “Reviewing a small pull request”')).toBeVisible()
  await expect(dot).toHaveCount(0)
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
})
