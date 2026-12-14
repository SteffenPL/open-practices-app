import { expect, test } from '@playwright/test'

test('published links keep their destinations and the image carousel cycles in both directions', async ({ page }, testInfo) => {
  const urls = ['https://exe.dev/', 'https://example.org/guide?q=1#details', 'https://example.net/a', 'https://example.net/b']
  const links = urls.map((url, i) => ({
    type: 'paragraph', children: [{ type: 'link', url, children: [{ type: 'text', text: i === 2 ? 'My notes' : url }] }],
  }))
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false } }))
  await page.route('**/api/feed', route => route.fulfill({ json: { items: [{
    id: 'p1', author: { id: 'writer', display_name: 'Writer' }, published_at: new Date().toISOString(),
    body: { root: { type: 'root', children: links } },
  }] } }))
  await page.route('**/api/preview?*', route => route.fulfill({ json: { image: 'https://example.org/card.png' } }))
  await page.route('https://example.org/card.png', route => route.fulfill({ contentType: 'image/png',
    body: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLbtAAAAABJRU5ErkJggg==', 'base64') }))
  await page.goto('/#/feed')
  const body = page.locator('.practice-body-content')
  await expect(body.getByRole('link', { name: 'exe.dev', exact: true })).toHaveAttribute('href', urls[0])
  await expect(body.getByRole('link', { name: 'example.org/guide?q=1#details' })).toHaveAttribute('href', urls[1])
  await expect(body.getByRole('link', { name: 'My notes' })).toHaveAttribute('href', urls[2])
  const cards = page.locator('.link-gallery-card:visible')
  await expect(cards).toHaveCount(testInfo.project.name === 'phone' ? 1 : 3)
  await expect(cards.first().locator('img')).toBeVisible()
  await page.getByRole('button', { name: 'Previous link previews' }).click()
  await expect(cards.first().locator('a')).toHaveAttribute('href', urls[3])
  await page.getByRole('button', { name: 'Next link previews' }).click()
  await expect(cards.first().locator('a')).toHaveAttribute('href', urls[0])
})

test('removing the fourth card restores the static gallery and failed thumbnails keep their link', async ({ page }) => {
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer', displayName: 'Writer' } }))
  await page.route('**/api/feed', route => route.fulfill({ json: { items: [] } }))
  await page.route('**/api/preview?*', route => route.fulfill({ json: {} }))
  await page.route('https://example.org/missing.png', route => route.fulfill({ status: 404, body: '' }))
  await page.goto('/#/feed')
  await page.getByRole('link', { name: /Post a practice/ }).click()
  const editor = page.getByRole('textbox', { name: 'Practice text' })
  const urls = ['https://example.org/missing.png', 'https://example.org/b', 'https://example.org/c', 'https://example.org/d']
  const failed = page.waitForResponse(urls[0])
  await editor.fill(urls.join(' '))
  await failed
  const first = page.locator('.link-gallery-card').first()
  await expect(first.locator('img')).toHaveCount(0)
  await expect(first.locator('a')).toHaveAttribute('href', urls[0])
  await page.getByRole('button', { name: 'Previous link previews' }).click()
  await page.getByRole('button', { name: `Remove ${urls[3]} from link gallery` }).click()
  await expect(page.getByRole('button', { name: 'Next link previews' })).toHaveCount(0)
  await expect(page.locator('.link-gallery-card:visible')).toHaveCount(3)
  await expect(editor.locator('a')).toHaveCount(4)
})
