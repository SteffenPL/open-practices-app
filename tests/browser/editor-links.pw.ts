import { expect, test } from '@playwright/test'

test('dismissing one preview keeps both inline links through publish and edit', async ({ page }) => {
  await page.route('**/auth/session', route => route.fulfill({
    json: { signedIn: true, profileId: 'writer', displayName: 'Writer' },
  }))
  await page.route('**/api/practices', route => {
    if (route.request().method() === 'GET') return route.fulfill({ json: { items: [] } })
    return route.fulfill({ json: { item: {
      id: 'p1', author: { id: 'writer', display_name: 'Writer' },
      body: route.request().postDataJSON().body, edit_until: new Date(Date.now() + 3600000).toISOString(), published_at: new Date().toISOString(),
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

test('the original edit deadline applies to open cards and direct edit links', async ({ page }) => {
  const published = new Date('2026-01-10T12:00:00Z')
  const deadline = new Date('2026-01-10T13:00:00Z')
  await page.clock.install({ time: new Date(deadline.getTime() - 30000) })
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer' } }))
  const post = {
    id: 'p1', author: { id: 'writer', display_name: 'Writer' },
    published_at: published.toISOString(), edit_until: deadline.toISOString(),
    body: { root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text: 'A tool I tried.' }] }] } },
  }
  await page.route('**/api/practices/p1', route => route.fulfill({ json: {
    item: post, replies: [{ ...post, id: 'c1', practice_id: 'p1' }],
  } }))
  await page.goto('/#/practices/p1?comments=1')
  await expect(page.getByRole('button', { name: 'Edit', exact: true })).toHaveCount(2)
  await expect(page.getByText('Mentioning a tool? Paste its URL.')).toBeVisible()
  await page.locator('.practice-card').getByRole('button', { name: 'Edit', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Save changes' })).toBeEnabled()
  await page.clock.fastForward(30000)
  await expect(page.getByRole('button', { name: 'Edit', exact: true })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Save changes' })).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Delete' })).toHaveCount(2)
  await page.reload()
  await expect(page.locator('.practice-card').getByText('A tool I tried.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Save changes' })).toHaveCount(0)
})
