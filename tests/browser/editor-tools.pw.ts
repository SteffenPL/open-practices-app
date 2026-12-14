import { expect, test } from '@playwright/test'

const profileId = '01892bdd-e208-4621-95ed-455459573954'

test.beforeEach(async ({ page }) => {
  await page.route('**/auth/session', route => route.fulfill({
    json: { signedIn: true, profileId, displayName: 'Test writer' },
  }))
  await page.route('**/api/feed', route => route.fulfill({ json: { items: [] } }))
  await page.goto('/#/feed')
  await page.getByRole('link', { name: /Post a practice/ }).click()
})

test('insert a mention and emoji at the caret and attach a local image', async ({ page }) => {
  const editor = page.getByRole('textbox', { name: 'Practice text' })
  await page.route('**/api/profiles/search?*', route => route.fulfill({
    json: { items: [{ id: profileId, display_name: 'Ada' }] },
  }))
  await editor.fill('Before after')
  await editor.press('Home')
  for (let i = 0; i < 7; i++) await page.keyboard.press('ArrowRight')
  await page.getByRole('button', { name: 'Mention profile' }).click()
  await page.getByRole('textbox', { name: 'Search profiles' }).fill('Ada')
  await page.getByText('Ada', { exact: true }).click()
  await expect(editor.locator('a')).toHaveAttribute('href', `/#/profile/${profileId}`)
  await page.keyboard.type('thanks ')
  await expect(editor).toHaveText('Before @Ada thanks after')
  await page.getByRole('button', { name: 'Insert emoji' }).click()
  await page.getByLabel('Type to search for an emoji').fill('octopus')
  await page.getByRole('gridcell', { name: /octopus/i }).first().click()
  await expect(editor).toContainText('🐙')
  await expect(editor.locator('a')).toHaveText('@Ada')
  const choosing = page.waitForEvent('filechooser')
  await page.getByRole('button', { name: 'Add image' }).click()
  const chooser = await choosing
  await chooser.setFiles({ name: 'sample.png', mimeType: 'image/png',
    buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLbtAAAAABJRU5ErkJggg==', 'base64') })
  await expect(editor.getByRole('img', { name: 'sample.png' })).toBeVisible()
})

test('paste a URL into prose and keep the link in the body', async ({ page }) => {
  const editor = page.getByRole('textbox', { name: 'Practice text' })
  await editor.fill('Read ')
  await editor.press('End')
  await editor.evaluate(field => {
    const data = new DataTransfer()
    data.setData('text/plain', 'https://example.org/reference')
    field.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }))
  })
  await expect(editor.locator('a')).toHaveAttribute('href', 'https://example.org/reference')
  await expect(editor.locator('a')).toHaveText('example.org/reference')
  await expect(page.locator('.link-gallery-card')).toHaveCount(1)
  await page.context().route('https://example.org/reference', route => route.fulfill({ body: 'Reference' }))
  const opened = page.waitForEvent('popup')
  await editor.locator('a').click()
  await expect(await opened).toHaveURL('https://example.org/reference')
})

test('clearing the last dismissed link restores the empty draft hint', async ({ page }) => {
  const editor = page.getByRole('textbox', { name: 'Practice text' })
  await editor.fill('https://example.org/draft')
  await page.getByRole('button', { name: /Remove .* from link gallery/ }).click()
  await editor.press('End')
  await editor.press('Shift+Home')
  await editor.press('Backspace')
  await expect(page.getByText('A sentence is enough to get started…')).toBeVisible()
})
