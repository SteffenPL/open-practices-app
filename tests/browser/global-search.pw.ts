import { expect, test } from '@playwright/test'

test('global search shows live results below the field and leaves global navigation usable', async ({ page }) => {
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false, loginAvailable: true } }))
  await page.route('**/api/search?*', async route => {
    const url = new URL(route.request().url())
    expect(url.searchParams.get('q')).toBe('printer')
    await route.fulfill({ json: {
      practices: [{ id: 'practice-1', permalink: '/practices/practice-1', body: { root: { children: [{ type: 'paragraph', children: [{ type: 'text', text: 'Calibrate the printer' }] }] } }, author: { display_name: 'Local writer' } }],
      replies: [], listings: [],
    } })
  })
  await page.goto('/#/')

  const input = page.getByRole('searchbox', { name: 'Search Practices, Skills and Bundles' })
  await input.fill('printer')
  const result = page.getByRole('link', { name: /Local writer.*Calibrate the printer/ })
  await expect(result).toBeVisible()
  await expect(result).toHaveAttribute('href', '/#/practices/practice-1')
  const searchBox = await page.locator('.global-search form').boundingBox()
  const resultsBox = await page.locator('.global-search-results').boundingBox()
  expect(searchBox).not.toBeNull()
  expect(resultsBox).not.toBeNull()
  expect(resultsBox!.y).toBeGreaterThanOrEqual(searchBox!.y + searchBox!.height)

  await input.press('ArrowDown')
  await expect(result).toBeFocused()
  await result.press('Escape')
  await expect(input).toBeFocused()
  await expect(page.locator('.global-search-results')).toHaveCount(0)
  const skills = page.getByRole('navigation', { name: 'Open Practices' }).getByRole('link', { name: 'Skills' })
  await expect(skills).toBeVisible()
  await skills.click()
  await expect(page).toHaveURL(/\/skills$/)
})
