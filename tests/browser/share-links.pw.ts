import { expect, test } from '@playwright/test'

const practiceId = '12345678-1234-4234-8234-123456789abc'
const artifactId = '22345678-1234-4234-8234-123456789abc'
const bundleId = '42345678-1234-4234-8234-123456789abc'
const questionId = '52345678-1234-4234-8234-123456789abc'
const commentId = '32345678-1234-4234-8234-123456789abc'
const body = { root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text: 'A useful public contribution.' }] }] } }
const author = { id: 'writer', display_name: 'A writer' }

test('share actions copy permanent URLs for practices, artifacts, and comments', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false, loginAvailable: true } }))
  await page.route('**/api/feed*', route => route.fulfill({ json: { items: [
    { id: practiceId, kind: 'practice', body, published_at: '2026-12-14T12:00:00Z', updated_at: '2026-12-14T12:00:00Z', author, permalink: `/#/practices/${practiceId}` },
    { id: questionId, kind: 'question', body, published_at: '2026-12-14T11:30:00Z', updated_at: '2026-12-14T11:30:00Z', author, permalink: `/#/practices/${questionId}` },
    { id: artifactId, category: 'skill', title: 'A reusable Skill', instructions: JSON.stringify(body), author, permalink: `/artifacts/${artifactId}`, createdAt: '2026-12-14T11:00:00Z' },
    { id: bundleId, category: 'bundle', title: 'A reusable Bundle', instructions: JSON.stringify(body), author, permalink: `/artifacts/${bundleId}`, createdAt: '2026-12-14T10:00:00Z' },
  ], has_more: false } }))
  await page.route(`**/api/practices/${practiceId}`, route => route.fulfill({ json: {
    item: { id: practiceId, kind: 'practice', body, published_at: '2026-12-14T12:00:00Z', author, permalink: `/#/practices/${practiceId}` },
    replies: [{ id: commentId, practice_id: practiceId, body, published_at: '2026-12-14T12:10:00Z', author, reply_to_id: null }], child_practices: [],
  } }))
  await page.route(`**/api/artifacts/${artifactId}?detail=1`, route => route.fulfill({ json: {
    item: { id: artifactId, profileId: author.id, category: 'skill', title: 'A reusable Skill', instructions: JSON.stringify(body), author, permalink: `/artifacts/${artifactId}`, createdAt: '2026-12-14T11:00:00Z' },
    replies: [{ id: commentId, artifact_id: artifactId, body, published_at: '2026-12-14T12:10:00Z', author, reply_to_id: null }],
  } }))

  await page.goto('/#/feed')
  const practice = page.locator('.practice-card').filter({ hasText: 'A useful public contribution.' }).first()
  await practice.getByRole('button', { name: 'Share' }).click()
  await expect(practice.getByRole('status')).toHaveText('Link copied')
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(`${new URL(page.url()).origin}/#/practices/${practiceId}`)

  const question = page.locator('.practice-card').filter({ hasText: 'A useful public contribution.' }).nth(1)
  await question.getByRole('button', { name: 'Share' }).click()
  await expect(question.getByRole('status')).toHaveText('Link copied')
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(`${new URL(page.url()).origin}/#/practices/${questionId}`)

  const artifact = page.locator('.artifact-card').filter({ hasText: 'A reusable Skill' }).first()
  await artifact.getByRole('button', { name: 'Share' }).click()
  await expect(artifact.getByRole('status')).toHaveText('Link copied')
  const artifactUrl = `${new URL(page.url()).origin}/artifacts/${artifactId}`
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(artifactUrl)

  const bundle = page.locator('.artifact-card').filter({ hasText: 'A reusable Bundle' }).first()
  await bundle.getByRole('button', { name: 'Share' }).click()
  await expect(bundle.getByRole('status')).toHaveText('Link copied')
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(`${new URL(page.url()).origin}/artifacts/${bundleId}`)

  await page.goto(`/#/practices/${practiceId}?comment=${commentId}`)
  const practiceComment = page.locator(`#reply-${commentId}`)
  await expect(practiceComment).toHaveClass(/discussion-reply-target/)
  await expect(page.getByRole('complementary', { name: 'Comments' })).toBeVisible()
  await expect(page).not.toHaveURL(/reply=/)
  await practiceComment.getByRole('button', { name: 'Share comment' }).click()
  await expect(practiceComment.getByRole('status')).toHaveText('Link copied')
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(`${new URL(page.url()).origin}/#/practices/${practiceId}?comment=${commentId}`)

  await page.goto(`/#/artifacts/${artifactId}?comment=${commentId}`)
  await expect(page.getByRole('heading', { name: 'Skill', exact: true })).toBeVisible()
  const artifactComment = page.locator(`#artifact-comment-${commentId}`)
  await expect(artifactComment).toHaveClass(/discussion-reply-target/)
  await artifactComment.getByRole('button', { name: 'Share comment' }).click()
  await expect(artifactComment.getByRole('status')).toHaveText('Link copied')
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(`${new URL(page.url()).origin}/#/artifacts/${artifactId}?comment=${commentId}`)
})

test('share shows a selectable absolute URL when the clipboard is unavailable', async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async () => { throw new Error('denied') } } }))
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false, loginAvailable: true } }))
  await page.route('**/api/feed*', route => route.fulfill({ json: { items: [{ id: practiceId, kind: 'practice', body, published_at: '2026-12-14T12:00:00Z', author }], has_more: false } }))
  await page.goto('/#/feed')
  const card = page.locator('.practice-card').filter({ hasText: 'A useful public contribution.' })
  await card.getByRole('button', { name: 'Share' }).click()
  const fallback = card.getByRole('textbox', { name: 'Share URL' })
  await expect(fallback).toHaveValue(`${new URL(page.url()).origin}/#/practices/${practiceId}`)
  await expect(fallback).toBeFocused()
  await card.getByRole('button', { name: 'Close' }).click()
  await expect(card.getByRole('button', { name: 'Share' })).toBeFocused()
  await card.getByRole('button', { name: 'Share' }).click()
  await card.getByRole('link', { name: 'Open link' }).click()
  await expect(page).toHaveURL(new RegExp(`/practices/${practiceId}$`))
})
