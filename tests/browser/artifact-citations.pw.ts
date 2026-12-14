import { expect, test } from '@playwright/test'

const artifact = {
  id: '33333333-3333-4333-8333-333333333333',
  title: 'Review a patch',
  category: 'skill',
  label: '@steffen/skills/review-a-patch',
  permalink: '/artifacts/33333333-3333-4333-8333-333333333333',
}

test.beforeEach(async ({ page }) => {
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: '01892bdd-e208-4621-95ed-455459573954', displayName: 'Test writer' } }))
  await page.route('**/api/feed', route => route.fulfill({ json: { items: [] } }))
  await page.route('**/api/artifact-citations/search?*', route => route.fulfill({ json: { items: [artifact] } }))
  await page.route('**/api/artifact-citations?*', route => {
    const url = new URL(route.request().url())
    return route.fulfill({ json: url.searchParams.has('url') ? { item: artifact } : { items: [artifact] } })
  })
  await page.goto('/#/feed')
  await page.getByRole('link', { name: /Post a practice/ }).click()
})

test('suggests a Skill path and inserts its immutable citation with the current label', async ({ page }) => {
  const editor = page.getByRole('textbox', { name: 'Practice text' })
  await editor.fill('@steffen/skills/rev')
  await expect(page.getByRole('option', { name: /Review a patch/ })).toBeVisible()
  await editor.press('ArrowDown')
  await editor.press('Enter')
  await expect(editor.locator('a')).toHaveAttribute('href', artifact.permalink)
  await expect(editor.locator('a')).toHaveText(artifact.label)
})

test('pasting a recognized short address inserts its permalink destination', async ({ page }) => {
  const editor = page.getByRole('textbox', { name: 'Practice text' })
  await editor.fill('Read ')
  await editor.press('End')
  await editor.evaluate((field, url) => {
    const data = new DataTransfer()
    data.setData('text/plain', url)
    field.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }))
  }, 'https://open-practices.example/u/steffen/skills/review-a-patch')
  await expect(editor.locator('a')).toHaveAttribute('href', artifact.permalink)
  await expect(editor.locator('a')).toHaveText(artifact.label)
})

test('a delayed pasted citation resolves in place without replacing text typed meanwhile', async ({ page }) => {
  let finishLookup!: () => void
  await page.route('**/api/artifact-citations?url=*', async route => {
    await new Promise<void>(resolve => { finishLookup = resolve })
    await route.fulfill({ json: { item: artifact } })
  })
  const editor = page.getByRole('textbox', { name: 'Practice text' })
  await editor.fill('Read ')
  await editor.press('End')
  await editor.evaluate((field, url) => {
    const data = new DataTransfer()
    data.setData('text/plain', url)
    field.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }))
  }, 'https://open-practices.example/u/steffen/skills/review-a-patch')
  await expect(editor.locator('a')).toHaveText('Resolving artifact link…')
  const publish = page.getByRole('button', { name: 'Publish practice' })
  await expect(publish).toBeDisabled()
  await editor.pressSequentially('after')
  await expect(editor).toContainText('after')
  await expect(publish).toBeDisabled()
  await expect.poll(() => Boolean(finishLookup)).toBe(true)
  finishLookup()
  await expect(editor.locator('a')).toHaveAttribute('href', artifact.permalink)
  await expect(editor.locator('a')).toHaveText(artifact.label)
  await expect(editor).toContainText('Read ')
  await expect(editor).toContainText('after')
  await expect(publish).toBeEnabled()
})

test('a delayed lookup preserves edits made to the pending citation label', async ({ page }) => {
  let finishLookup!: () => void
  await page.route('**/api/artifact-citations?url=*', async route => {
    await new Promise<void>(resolve => { finishLookup = resolve })
    await route.fulfill({ json: { item: artifact } })
  })
  const editor = page.getByRole('textbox', { name: 'Practice text' })
  await editor.fill('Read ')
  await editor.press('End')
  await editor.evaluate((field, url) => {
    const data = new DataTransfer()
    data.setData('text/plain', url)
    field.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }))
  }, 'https://open-practices.example/u/steffen/skills/review-a-patch')
  const pendingLink = editor.locator('a')
  await expect(pendingLink).toBeVisible()
  await expect.poll(() => Boolean(finishLookup)).toBe(true)
  await editor.evaluate(root => {
    const link = root.querySelector('a')
    const text = link ? document.createTreeWalker(link, NodeFilter.SHOW_TEXT).nextNode() : null
    if (!text) throw new Error('Pending link text was not found.')
    const selection = window.getSelection()
    const range = document.createRange()
    range.setStart(text, 0)
    range.setEnd(text, Math.min(9, text.textContent?.length ?? 0))
    selection?.removeAllRanges()
    selection?.addRange(range)
  })
  await page.keyboard.type('My')
  finishLookup()
  await expect(pendingLink).toHaveAttribute('href', artifact.permalink)
  await expect(editor).toContainText('My')
  await expect(editor).not.toContainText('Resolving artifact link…')
})

test('redoing a paste after its first lookup finishes starts a fresh lookup', async ({ page }) => {
  let finishFirstLookup!: () => void
  let lookupCount = 0
  await page.route('**/api/artifact-citations?url=*', async route => {
    lookupCount += 1
    if (lookupCount === 1) {
      await new Promise<void>(resolve => { finishFirstLookup = resolve })
    }
    await route.fulfill({ json: { item: artifact } })
  })
  const editor = page.getByRole('textbox', { name: 'Practice text' })
  await editor.fill('Read ')
  await editor.press('End')
  await editor.evaluate((field, url) => {
    const data = new DataTransfer()
    data.setData('text/plain', url)
    field.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }))
  }, 'https://open-practices.example/u/steffen/skills/review-a-patch')
  const publish = page.getByRole('button', { name: 'Publish practice' })
  await expect(editor.locator('a')).toHaveText('Resolving artifact link…')
  await expect.poll(() => Boolean(finishFirstLookup)).toBe(true)

  await editor.press('Control+z')
  await expect(editor.locator('a')).toHaveCount(0)
  const firstResponse = page.waitForResponse(response => response.url().includes('/api/artifact-citations?url='))
  finishFirstLookup()
  await firstResponse

  await editor.press('Control+Shift+z')
  await expect(editor.locator('a')).toHaveText(artifact.label)
  await expect(editor.locator('a')).toHaveAttribute('href', artifact.permalink)
  await expect(publish).toBeEnabled()
  await expect.poll(() => lookupCount).toBe(2)
})

test('published and reopened Practices refresh generated labels while preserving custom labels', async ({ page }) => {
  const practiceId = '44444444-4444-4444-8444-444444444444'
  const body = { root: { type: 'root', children: [{ type: 'paragraph', children: [
    { type: 'link', url: artifact.permalink, title: 'open-practices:artifact-citation', children: [
      { type: 'text', text: '@steffen/skills/old-', format: 1 },
      { type: 'text', text: 'title' },
    ] },
    { type: 'text', text: ' and ' },
    { type: 'link', url: artifact.permalink, children: [{ type: 'text', text: 'my own label' }] },
  ] }] } }
  await page.route(`**/api/practices/${practiceId}`, route => route.fulfill({ json: {
    item: { id: practiceId, body, edit_until: new Date(Date.now() + 3600000).toISOString(), published_at: '2026-12-01T00:00:00Z', permalink: `/#/practices/${practiceId}`, author: { id: '01892bdd-e208-4621-95ed-455459573954', display_name: 'Test writer' } },
    replies: [], child_practices: [],
  } }))
  await page.goto(`/#/practices/${practiceId}`)
  const publishedLinks = page.locator('.practice-card .practice-body a')
  await expect(publishedLinks.nth(0)).toHaveAttribute('href', artifact.permalink)
  await expect(publishedLinks.nth(0)).toHaveText(artifact.label)
  await expect(publishedLinks.nth(1)).toHaveText('my own label')
  await page.locator('.practice-detail-content > .practice-card').getByRole('button', { name: 'Edit' }).click()
  const editorLinks = page.getByRole('textbox', { name: 'Practice text' }).locator('a')
  await expect(editorLinks).toHaveCount(2)
  await expect(editorLinks.filter({ hasText: artifact.label })).toHaveCount(1)
  await expect(editorLinks.filter({ hasText: 'my own label' })).toHaveCount(1)
})
