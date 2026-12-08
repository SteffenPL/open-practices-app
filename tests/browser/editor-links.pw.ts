import { expect, test } from '@playwright/test'

test('dismissing one preview keeps both inline links through publish and edit', async ({ page }) => {
  await page.route('**/auth/session', route => route.fulfill({
    json: { signedIn: true, profileId: 'writer', displayName: 'Writer' },
  }))
  await page.route('**/api/practices', route => {
    if (route.request().method() === 'GET') return route.fulfill({ json: { items: [] } })
    return route.fulfill({ json: { item: {
      id: 'p1', author: { id: 'writer', display_name: 'Writer' },
      body: route.request().postDataJSON().body, published_at: new Date().toISOString(),
    } } })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'New post' }).click()
  const editor = page.getByRole('textbox', { name: 'Practice text' })
  const first = 'https://example.com/start'
  const second = 'https://example.org/guide'
  await editor.click()
  await page.keyboard.type(`Compare ${first} and ${second}. `)
  await expect(editor.locator('a')).toHaveCount(2)
  await expect(editor.locator('a')).toHaveText(['example.com/start', 'example.org/guide'])
  await page.getByRole('button', { name: `Remove ${first} from link gallery` }).click()
  await expect(editor.locator('a')).toHaveCount(2)
  await page.getByRole('button', { name: 'Publish practice' }).click()
  const post = page.locator('.practice-card')
  await expect(post.getByRole('link', { name: 'example.com/start', exact: true })).toHaveAttribute('href', first)
  await expect(post.locator('.link-gallery-card')).toHaveCount(1)
  await expect(post.locator('.link-gallery-card a')).toHaveAttribute('href', second)
  await post.getByRole('button', { name: 'Edit', exact: true }).click()
  await expect(post.locator('[contenteditable=true] a')).toHaveText(['example.com/start', 'example.org/guide'])
  await expect(post.locator('.link-gallery-card')).toHaveCount(1)
})
