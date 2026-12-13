import { expect, test } from '@playwright/test'

test('home page helps visitors start a search, browse posts, or ask a question', async ({ page }) => {
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false, loginAvailable: true } }))
  await page.route('**/api/feed*', route => route.fulfill({ json: { items: [], has_more: false } }))
  await page.route('**/api/practices?kind=question', route => route.fulfill({ json: { items: [], has_more: false } }))
  await page.goto('/#/')

  await expect(page.getByRole('heading', { name: 'What would you like to do better?' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Worth trying' })).toBeVisible()

  const search = page.getByRole('searchbox', { name: 'What would you like to do better?' })
  await search.focus()
  await expect(page.getByText('Search text is sent to LunaRoute to find related community posts.')).toBeVisible()
  await search.fill('bilingual email')
  await search.press('Enter')
  await expect(page).toHaveURL(/\/search\?q=bilingual%20email$/)

  await page.goto('/#/')
  await page.getByRole('link', { name: 'Browse the latest posts' }).click()
  await expect(page).toHaveURL(/\/feed$/)

  await page.goto('/#/')
  await expect(page.getByRole('link', { name: 'Ask the community · sign in to post' })).toBeVisible()
  await page.getByRole('link', { name: 'Ask the community · sign in to post' }).click()
  await expect(page.getByText('Sign in to ask the community')).toBeVisible()
})

test('home content fits a narrow phone screen without horizontal overflow', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 })
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false, loginAvailable: true } }))
  await page.goto('/#/')
  await expect(page.getByRole('heading', { name: 'What would you like to do better?' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  const search = page.getByRole('searchbox', { name: 'What would you like to do better?' })
  await expect(search).toBeVisible()
  await search.focus()
  await expect(page.getByText('Search text is sent to LunaRoute to find related community posts.')).toBeVisible()
})
