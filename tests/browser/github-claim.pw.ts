import { expect, test } from '@playwright/test'

test('profile owner can reach GitHub verification and disconnect it without mobile overflow', async ({ page }) => {
  await page.route('**/auth/session', route => route.fulfill({ json: {
    signedIn: true, loginAvailable: true, profileId: 'profile-owner', displayName: 'Ada',
  } }))
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url())
    if (url.pathname === '/api/profile') return route.fulfill({ json: {
      id: 'profile-owner', displayName: 'Ada', githubHandle: 'ada-manual', pictureUrl: null,
    } })
    if (url.pathname === '/api/profile/github-claim' && route.request().method() === 'GET') {
      return route.fulfill({ json: { verifiedLogin: 'ada-github' } })
    }
    if (url.pathname === '/api/profile/github-claim' && route.request().method() === 'DELETE') {
      return route.fulfill({ json: { verified: false } })
    }
    if (url.pathname === '/api/profile/groups') return route.fulfill({ json: { members: [{
      id: 'profile-owner', displayName: 'Ada', githubHandle: 'ada-manual', pictureUrl: null, primary: true,
    }] } })
    if (url.pathname === '/api/bots') return route.fulfill({ json: { items: [] } })
    if (url.pathname === '/api/tokens') return route.fulfill({ json: { items: [] } })
    return route.fulfill({ status: 404, json: { error: 'Not found.' } })
  })

  await page.goto('/#/settings')
  await expect(page.getByRole('heading', { name: 'Settings' })).toBeVisible()
  await page.getByRole('link', { name: 'Accounts', exact: true }).click()
  await expect(page.getByText('Connected as @ada-github.')).toBeVisible()
  await expect(page.getByText(/does not list repositories or imply repository ownership/i)).toBeVisible()
  await page.getByRole('button', { name: 'Disconnect GitHub' }).click()
  await expect(page.getByRole('link', { name: 'Verify with GitHub' })).toHaveAttribute('href', '/auth/github/claim/start')
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
})
