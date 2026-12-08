import { expect, test } from '@playwright/test'

test('readers can page through 1,000 practices and open the oldest', async ({ page }) => {
  test.setTimeout(120_000)
  const timestamp = '2026-12-07T10:00:00Z'
  const items = Array.from({ length: 1000 }, (_, index) => {
    const id = '12345678-1234-4234-8234-' + String(1000 - index).padStart(12, '0')
    return {
      id, permalink: '/practices/' + id, published_at: timestamp,
      author: { id: 'writer', display_name: 'Ada' },
      body: { root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text: 'Practice ' + (index + 1) }] }] } },
    }
  })
  const oldest = items[999]
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false } }))
  await page.route(url => url.pathname === '/api/practices', route => {
    const params = new URL(route.request().url()).searchParams
    const cursor = params.get('before_id')
    const start = cursor ? items.findIndex(item => item.id === cursor) + 1 : 0
    if (cursor) {
      expect(start).toBeGreaterThan(0)
      expect(params.get('before')).toBe(timestamp)
    }
    return route.fulfill({ json: { items: items.slice(start, start + 20), has_more: start + 20 < items.length } })
  })
  await page.route('**/api/practices/' + oldest.id, route => route.fulfill({ json: { item: oldest, replies: [], child_practices: [] } }))
  await page.goto('/')
  const feed = page.getByRole('region', { name: 'Practices' })
  const links = feed.locator('a[aria-label="Open Practice"]')
  const more = feed.getByRole('button', { name: 'Load more practices' })
  await expect(links).toHaveCount(20)
  for (let count = 40; count <= items.length; count += 20) {
    await more.click()
    await expect(links).toHaveCount(count)
  }
  await expect(more).toHaveCount(0)
  const destinations = await links.evaluateAll(nodes => nodes.map(node => node.getAttribute('href')))
  expect(destinations).toEqual(items.map(item => '#' + item.permalink))
  await links.last().click()
  await expect(page).toHaveURL(new RegExp(oldest.id + '$'))
  await expect(page.getByText('Practice 1000', { exact: true })).toBeVisible()
})
