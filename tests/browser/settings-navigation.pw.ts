import { expect, test } from '@playwright/test'

test('issue a token with the defaults and open agent setup directly', async ({ page }) => {
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'owner' } }))
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname
    if (path === '/api/tokens' && route.request().method() === 'POST') {
      expect(route.request().postDataJSON()).toMatchObject({ tier: 'read-only', userScope: 'trusted', contentScope: 'trusted_and_used' })
      return route.fulfill({ json: { token: 'op_fixture' } })
    }
    const json = path === '/api/bots' ? { items: [{ id: 'bot', ownerProfileId: 'owner', name: 'Writer', pictureUrl: null, owner: { displayName: 'Ada', pictureUrl: null } }] }
      : path === '/api/profile' ? { id: 'owner', displayName: 'Ada' } : { items: [] }
    return route.fulfill({ json })
  })
  await page.goto('/#/api')
  await page.getByRole('link', { name: 'Create token' }).click()
  const dialog = page.getByRole('dialog', { name: 'Issue an access token' })
  await expect(dialog.getByLabel('Token name')).toBeFocused()
  await expect(page.getByRole('tablist')).toHaveCount(0)
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Issue token' })).toBeFocused()
  await page.getByRole('button', { name: 'Issue token' }).click()
  await dialog.getByRole('button', { name: 'Create token' }).click()
  await expect(page).toHaveURL(/settings\?tab=setup$/)
  await expect(page.getByLabel('New access token')).toBeFocused()
  await expect(page.getByRole('tablist')).toHaveCount(1)
  await page.getByRole('tab', { name: 'Windows' }).click()
  await expect(page.getByLabel('PowerShell command')).toBeVisible()
  await page.getByRole('button', { name: 'Dismiss' }).click()
  await page.getByRole('navigation', { name: 'Settings sections' }).getByRole('link', { name: 'Trusted people' }).click()
  await expect(page.getByLabel('Find a person to trust')).toBeVisible()
  await page.goBack()
  await expect(page.getByLabel('New access token')).toHaveCount(0)
  await expect(page.getByRole('tablist', { name: 'Operating system' })).toBeVisible()
  await page.goto('/#/settings?tab=bots')
  const botAvatar = page.locator('.bot-avatar').first()
  await expect(botAvatar).toBeVisible()
  await expect(botAvatar.locator('.bot-avatar-owner')).toBeVisible()
  await expect(botAvatar.locator('.bot-avatar-owner')).toHaveCSS('width', '28.7969px')
  await expect(botAvatar).toHaveCSS('background-color', 'rgb(83, 83, 83)')
})

test('signed-out settings offers a single Google sign-in action', async ({ page }) => {
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false } }))
  await page.goto('/#/settings?tab=setup')
  await expect(page.getByRole('main').getByRole('link', { name: 'Sign in with Google' })).toBeVisible()
  await expect(page.locator('a[href^="/auth/google/start"]')).toHaveCount(1)
  await page.getByRole('link', { name: 'API', exact: true }).click()
  await expect(page.getByRole('navigation', { name: 'Account' }).getByRole('link', { name: 'Sign in' })).toBeVisible()
})
