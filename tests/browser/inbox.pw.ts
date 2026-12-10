import { expect, test } from '@playwright/test'

const records = [
  { id: 'comment-1', kind: 'comment', actorName: 'Ada', targetLabel: 'Review a patch', excerpt: 'This checklist caught a subtle issue.', url: '/practices/practice-1?reply=comment-1', createdAt: '2026-12-08T12:00:00Z' },
  { id: 'use-1', kind: 'use', actorName: 'Grace', targetLabel: 'Release Bundle', excerpt: '', url: '/artifacts/artifact-1', createdAt: '2026-12-07T12:00:00Z' },
]

test('inbox lists activity newest first and loads another cursor page', async ({ page }) => {
  const requests: string[] = []
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer', displayName: 'Writer' } }))
  await page.route('**/api/inbox**', async route => {
    const url = new URL(route.request().url())
    requests.push(url.searchParams.get('cursor') || 'first')
    if (url.searchParams.has('cursor')) return route.fulfill({ json: { items: [records[1]], nextCursor: null } })
    return route.fulfill({ json: { items: records.slice(0, 1), nextCursor: 'older-page' } })
  })
  await page.goto('/#/inbox')
  await expect(page.getByRole('heading', { name: 'Inbox' })).toBeVisible()
  await expect(page.getByText('Ada commented on Review a patch')).toBeVisible()
  await expect(page.getByRole('link', { name: /Ada commented on Review a patch/ })).toHaveAttribute('href', '#/practices/practice-1?reply=comment-1')
  await expect(page.getByRole('button', { name: 'Load more' })).toBeVisible()
  await page.getByRole('button', { name: 'Load more' }).click()
  await expect(page.getByText('Grace used Release Bundle')).toBeVisible()
  expect(requests[0]).toBe('first')
  expect(requests.filter(cursor => cursor !== 'first')).toEqual(['older-page'])
  if (page.viewportSize()!.width <= 600) {
    await expect(page.locator('.inbox-nav-link')).toBeHidden()
  } else {
    await expect(page.getByRole('navigation', { name: 'Open Practices' }).getByRole('link', { name: 'Inbox' })).toBeVisible()
  }
})

test('mobile account menu links to inbox and signed-out inbox offers sign in', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 850 })
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer', displayName: 'Writer' } }))
  await page.route('**/api/inbox**', route => route.fulfill({ json: { items: [], nextCursor: null } }))
  await page.goto('/#/inbox')
  await expect(page.getByText('No activity yet.')).toBeVisible()
  await page.locator('summary.account-trigger').click()
  await page.locator('.account-panel').getByRole('link', { name: 'Inbox' }).click()
  await expect(page).toHaveURL(/inbox$/)
  await expect(page.locator('details.account-dropdown')).not.toHaveJSProperty('open', true)
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)

  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false, loginAvailable: true } }))
  await page.reload()
  await expect(page.getByRole('main').getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/auth/google/start?inbox=1')
})

test('inbox retries failed requests and keeps older page retries on the same cursor', async ({ page }) => {
  let cursorAttempts = 0
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer' } }))
  await page.route('**/api/inbox**', async route => {
    const url = new URL(route.request().url())
    if (url.searchParams.has('cursor')) {
      cursorAttempts += 1
      if (cursorAttempts === 1) return route.fulfill({ status: 503, json: { error: 'Try again.' } })
      return route.fulfill({ json: { items: [records[1]], nextCursor: null } })
    }
    return route.fulfill({ json: { items: [records[0]], nextCursor: 'older-page' } })
  })
  await page.goto('/#/inbox')
  await page.getByRole('button', { name: 'Load more' }).click()
  await expect(page.getByRole('alert')).toContainText('Could not load your inbox.')
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByText('Grace used Release Bundle')).toBeVisible()
  expect(cursorAttempts).toBe(2)
})
