import { expect, test } from '@playwright/test'

const records = [
  { id: 'comment-1', kind: 'comment', actorName: 'Ada', targetLabel: 'Review a patch', excerpt: 'This checklist caught a subtle issue.', url: '/practices/practice-1?reply=comment-1', createdAt: '2026-12-08T12:00:00Z' },
  { id: 'use-1', kind: 'use', actorName: 'Grace', targetLabel: 'Release Bundle', excerpt: '', url: '/artifacts/artifact-1', createdAt: '2026-12-07T12:00:00Z' },
]

test('inbox lists activity newest first and loads another cursor page', async ({ page }) => {
  const requests: string[] = []
  let hasUnread = true
  let releaseOpen!: () => void
  const openGate = new Promise<void>(resolve => { releaseOpen = resolve })
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer', displayName: 'Writer' } }))
  await page.route('**/api/profile/inbox-status', route => route.fulfill({ json: { hasUnread } }))
  await page.route('**/api/inbox**', async route => {
    if (route.request().method() === 'POST') {
      requests.push('open')
      await openGate
      hasUnread = false
      return route.fulfill({ json: { items: records.slice(0, 1), nextCursor: 'older-page' } })
    }
    const url = new URL(route.request().url())
    requests.push(url.searchParams.get('cursor') || 'first')
    if (url.searchParams.has('cursor')) return route.fulfill({ json: { items: [records[1]], nextCursor: null } })
    return route.fulfill({ json: { items: records.slice(0, 1), nextCursor: 'older-page' } })
  })
  await page.goto('/#/about')
  await page.getByRole('button', { name: /Inbox/ }).click()
  await expect(page.locator('.account-notification-dot')).toBeVisible()
  await expect(page.locator('.inbox-trigger')).toHaveAttribute('aria-label', /unread activity/)
  releaseOpen()
  await expect(page.getByRole('heading', { name: 'Inbox' })).toBeVisible()
  await expect(page.locator('.account-notification-dot')).toHaveCount(0)
  await expect(page.getByText('Ada commented on Review a patch')).toBeVisible()
  await expect(page.getByRole('link', { name: /Ada commented on Review a patch/ })).toHaveAttribute('href', '#/practices/practice-1?reply=comment-1')
  await expect(page.getByRole('button', { name: 'Load more' })).toBeVisible()
  await page.getByRole('button', { name: 'Load more' }).click()
  await expect(page.getByText('Grace used Release Bundle')).toBeVisible()
  expect(requests).toContain('open')
  expect(requests.filter(request => request !== 'open')).toEqual(['older-page'])
  await expect(page.getByRole('button', { name: 'Inbox', exact: true })).toBeVisible()
  await page.locator('.inbox-trigger').click()
  await expect(page.getByText('Grace used Release Bundle')).toHaveCount(0)
  await expect(page).toHaveURL(/#\/$/)
  await page.locator('.inbox-trigger').click()
  await expect(page.getByText('Ada commented on Review a patch')).toBeVisible()
  expect(requests.filter(request => request === 'open')).toHaveLength(2)
  await page.getByRole('link', { name: /Ada commented/ }).click()
  await expect(page).toHaveURL(/practices\/practice-1\?reply=comment-1$/)
  await expect(page.getByRole('dialog', { name: 'Inbox' })).toHaveCount(0)
})

test('mobile inbox dismisses in place and stays hidden when signed out', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 850 })
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer', displayName: 'Writer' } }))
  await page.route('**/api/profile/inbox-status', route => route.fulfill({ json: { hasUnread: false } }))
  await page.route('**/api/inbox**', route => route.fulfill({ json: { items: [], nextCursor: null } }))
  await page.goto('/#/about')
  await page.getByRole('button', { name: 'Inbox', exact: true }).click()
  await expect(page.getByText('No activity yet.')).toBeVisible()
  await expect(page).toHaveURL(/#\/$/)
  await page.keyboard.press('Escape')
  await expect(page.locator('.inbox-trigger')).toBeFocused()
  await page.locator('.inbox-trigger').click()
  await page.getByRole('heading', { name: 'What would you like to do better?' }).click()
  await expect(page.getByRole('dialog', { name: 'Inbox' })).toHaveCount(0)
  await expect(page.locator('details.account-dropdown')).not.toHaveJSProperty('open', true)
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)

  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false, loginAvailable: true } }))
  await page.reload()
  await expect(page.locator('.site-login')).toBeVisible()
  await expect(page.locator('.inbox-trigger')).toHaveCount(0)
})

test('inbox retries failed requests and keeps older page retries on the same cursor', async ({ page }) => {
  let cursorAttempts = 0
  let failOpen = true
  let releaseOpen!: () => void
  const openGate = new Promise<void>(resolve => { releaseOpen = resolve })
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer' } }))
  await page.route('**/api/profile/inbox-status', route => route.fulfill({ json: { hasUnread: true } }))
  await page.route('**/api/inbox**', async route => {
    if (route.request().method() === 'POST') {
      await openGate
      if (failOpen) return route.fulfill({ status: 503, json: { error: 'Try again.' } })
      return route.fulfill({ json: { items: [records[0]], nextCursor: 'older-page' } })
    }
    const url = new URL(route.request().url())
    if (url.searchParams.has('cursor')) {
      cursorAttempts += 1
      if (cursorAttempts === 1) return route.fulfill({ status: 503, json: { error: 'Try again.' } })
      return route.fulfill({ json: { items: [records[1]], nextCursor: null } })
    }
    return route.fulfill({ json: { items: [records[0]], nextCursor: 'older-page' } })
  })
  await page.goto('/#/about')
  await page.getByRole('button', { name: /Inbox/ }).click()
  await expect(page.locator('.account-notification-dot')).toBeVisible()
  releaseOpen()
  await expect(page.getByRole('alert')).toContainText('Could not load your inbox.')
  await expect(page.locator('.account-notification-dot')).toBeVisible()
  failOpen = false
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.locator('.account-notification-dot')).toHaveCount(0)
  await page.getByRole('button', { name: 'Load more' }).click()
  await expect(page.getByRole('alert')).toContainText('Could not load your inbox.')
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByText('Grace used Release Bundle')).toBeVisible()
  expect(cursorAttempts).toBe(2)
})
