import { expect, test } from '@playwright/test'

test('global search shows live results below the field and leaves global navigation usable', async ({ page }) => {
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false, loginAvailable: true } }))
  await page.route('**/api/search?*', async route => {
    const url = new URL(route.request().url())
    expect(url.searchParams.get('q')).toBe('printer')
    await route.fulfill({ json: {
      practices: [
        { id: 'practice-1', permalink: '/practices/practice-1', body: { root: { children: [{ type: 'paragraph', children: [{ type: 'text', text: 'Calibrate the printer' }] }] } }, author: { display_name: 'Local writer' } },
        { id: 'question-1', kind: 'question', permalink: '/practices/question-1', body: { root: { children: [{ type: 'paragraph', children: [{ type: 'text', text: 'Which printer setting should I use?' }] }] } }, author: { display_name: 'Curious reader' } },
      ],
      replies: [], listings: [],
    } })
  })
  await page.goto('/#/api')
  const input = page.getByRole('searchbox', { name: 'Search Practices, Questions, Skills and Bundles' })
  const navigation = page.getByRole('navigation', { name: 'Open Practices', exact: true })
  const home = navigation.getByRole('link', { name: 'Home' })
  for (const width of [320, 768, 1280]) {
    await page.setViewportSize({ width, height: 800 })
    await page.goto('/#/api')
    await home.waitFor()
    const tab = (await navigation.getByRole('link', { name: 'API', exact: true }).boundingBox())!
    const field = (await page.locator('header .global-search').boundingBox())!
    if (width <= 760) {
      expect(field.y + field.height).toBeLessThanOrEqual(tab.y + 1)
    } else {
      expect(field.x).toBeGreaterThanOrEqual(tab.x + tab.width - 1)
      expect(field.y).toBeLessThan(tab.y + tab.height)
      expect(field.y + field.height).toBeGreaterThan(tab.y)
    }
    // On phones the visible magnifier opens the input underneath it.
    const icon = (await page.locator('header').getByRole('button', { name: 'Search', exact: true }).boundingBox())!
    await page.mouse.click(icon.x + icon.width / 2, icon.y + icon.height / 2)
    await expect(input).toBeFocused()
    await expect(page.getByText('Search text is sent to LunaRoute to find related community posts.')).toBeVisible()
    await input.fill('printer')
    const result = page.getByRole('link', { name: /Local writer.*Calibrate the printer/ })
    await expect(result).toHaveAttribute('href', '/#/practices/practice-1')
    await expect(page.getByRole('heading', { name: 'Questions' })).toBeVisible()
    await expect(page.getByRole('link', { name: /Curious reader.*Which printer setting should I use/ })).toBeVisible()
    const form = (await page.locator('header .global-search form').boundingBox())!
    const results = (await page.locator('header .global-search-results').boundingBox())!
    expect(results.y).toBeGreaterThanOrEqual(form.y + form.height - 1)
    expect(results.x).toBeGreaterThanOrEqual(0)
    expect(results.x + results.width).toBeLessThanOrEqual(width)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)

    await input.press('ArrowDown')
    await expect(result).toBeFocused()
    await result.press('Escape')
    await expect(input).toBeFocused()
    await expect(page.locator('.global-search-results')).toHaveCount(0)
    await input.fill('')
    await page.getByRole('heading', { name: /API/ }).first().click()
    await navigation.getByRole('link', { name: 'Skills' }).click()
    await expect(page).toHaveURL(/\/skills$/)
  }
})
