import { expect, test } from '@playwright/test'

test('the empty editor hint stays inside the writing area below the toolbar', async ({ page }) => {
  await page.route('**/auth/session', route => route.fulfill({
    json: { signedIn: true, loginAvailable: true, profileId: 'test-writer', displayName: 'Test writer' },
  }))
  await page.route('**/api/feed', route => route.fulfill({ json: { items: [], has_more: false } }))
  await page.goto('/#/feed')
  await page.getByRole('link', { name: /Post a practice/ }).click()
  const toolbar = page.getByRole('toolbar', { name: 'Text formatting' })
  const editor = page.getByRole('textbox', { name: 'Practice text' })
  const hint = page.getByText('A sentence is enough to get started…', { exact: true })
  async function expectHintInEditor() {
    await expect(hint).toBeVisible()
    await expect.poll(async () => {
      const [bar, field, label] = await Promise.all([
        toolbar.boundingBox(), editor.boundingBox(), hint.boundingBox(),
      ])
      if (!bar || !field || !label) return false
      return label.y >= Math.max(bar.y + bar.height, field.y)
        && label.y + label.height <= field.y + field.height
        && label.x >= field.x && label.x + label.width <= field.x + field.width
    }, { message: 'The entire hint should sit inside the textbox, below the toolbar' }).toBe(true)
  }

  await expect(toolbar).toBeHidden()
  await page.getByRole('button', { name: /toggle formatting/i }).click()
  await editor.focus()
  await page.evaluate(() => document.fonts.ready.then(() => true))
  await expectHintInEditor()
  await editor.fill('Draft Practice')
  await expect(hint).toBeHidden()
  await editor.fill('')
  const toggle = page.getByRole('button', { name: /toggle formatting/i })
  await toggle.click()
  await expect(toolbar).toBeHidden()
  await toggle.click()
  await expect(toolbar).toBeVisible()
  await expectHintInEditor()
})
