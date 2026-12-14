import { expect, test } from '@playwright/test'

test('Feed keeps all collections under one page and filters the selected type', async ({ page }) => {
  const practiceKinds: string[] = []
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false, loginAvailable: true } }))
  await page.route('**/api/feed*', route => route.fulfill({ json: { items: [], has_more: false } }))
  await page.route('**/api/practices?*', route => {
    practiceKinds.push(new URL(route.request().url()).searchParams.get('kind') || '')
    return route.fulfill({ json: { items: [], has_more: false } })
  })
  await page.route('**/api/artifacts?category=*', route => {
    const category = new URL(route.request().url()).searchParams.get('category')
    return route.fulfill({ json: { items: [{
      id: `${category}-one`, profileId: 'writer', category, title: `${category} resource`, name: `${category} resource`, slug: `${category}-resource`,
      instructions: 'Reusable guidance.', author: { id: 'writer', display_name: 'Writer' },
    }] } })
  })

  await page.goto('/#/feed')
  await expect(page.getByRole('heading', { name: 'Feed' })).toBeVisible()
  const filters = page.getByRole('navigation', { name: 'Filter feed by type' })
  await expect(filters.getByRole('link')).toHaveText(['All', 'Questions', 'Practices', 'Skills', 'Bundles'])
  await expect(filters.getByRole('link', { name: 'All' })).toHaveAttribute('aria-current', 'page')
  await expect(page.getByRole('link', { name: /Post a practice/ })).toHaveAttribute('href', '#/feed?compose=practice')
  await expect(page.getByRole('link', { name: 'Ask a question' })).toHaveAttribute('href', '#/feed?compose=question')
  await expect(page.getByRole('link', { name: 'New Skill' })).toHaveAttribute('href', '/auth/google/start?create=skill')
  await expect(page.getByRole('link', { name: 'New Bundle' })).toHaveAttribute('href', '/auth/google/start?create=bundle')

  await filters.getByRole('link', { name: 'Questions' }).click()
  await expect(page).toHaveURL(/#\/feed\?type=question$/)
  await expect(page.getByText('No questions yet. Start the conversation.')).toBeVisible()
  await expect.poll(() => practiceKinds).toContain('question')

  await filters.getByRole('link', { name: 'Practices' }).click()
  await expect(page).toHaveURL(/#\/feed\?type=practice$/)
  await expect(page.getByText('No practices shared yet.')).toBeVisible()
  await expect.poll(() => practiceKinds).toContain('practice')

  await filters.getByRole('link', { name: 'Skills' }).click()
  await expect(page).toHaveURL(/#\/feed\?type=skill$/)
  await expect(filters.getByRole('link', { name: 'Skills' })).toHaveAttribute('aria-current', 'page')
  await expect(page.getByRole('region', { name: 'Skills' }).getByText('skill resource')).toBeVisible()

  await filters.getByRole('link', { name: 'Bundles' }).click()
  await expect(page).toHaveURL(/#\/feed\?type=bundle$/)
  await expect(page.getByRole('region', { name: 'Bundles' }).getByText('bundle resource')).toBeVisible()
  await filters.getByRole('link', { name: 'All' }).click()
  await expect(page).toHaveURL(/#\/feed$/)

  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
})
