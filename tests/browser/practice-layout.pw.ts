import { expect, test } from '@playwright/test'

test('Practice detail keeps reactions in the reading column and replies beside it', async ({ page }) => {
  const practiceId = '12345678-1234-1234-1234-123456789abc'
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false, loginAvailable: true } }))
  await page.route(`**/api/practices/${practiceId}`, route => route.fulfill({ json: {
    item: {
      id: practiceId,
      body: { root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text: 'A useful Practice.' }] }] } },
      published_at: '2026-12-07T10:00:00Z', permalink: `/#/practices/${practiceId}`,
      author: { id: 'writer', display_name: 'Writer' }, like_count: 2, use_count: 3, reply_count: 1,
    },
    replies: [{
      id: 'abcdefab-1234-1234-1234-123456789abc', practice_id: practiceId,
      body: { root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text: 'A useful reply.' }] }] } },
      published_at: '2026-12-07T10:05:00Z', permalink: `/#/practices/${practiceId}?reply=abcdefab-1234-1234-1234-123456789abc`,
      reply_to_id: null, author: { id: 'reader', display_name: 'Reader' },
    }], child_practices: [],
  } }))
  await page.goto(`/#/practices/${practiceId}`)

  const practice = page.getByRole('article').filter({ hasText: 'A useful Practice.' })
  await expect(practice.getByRole('button', { name: 'Like · 2' })).toBeVisible()
  await expect(practice.getByRole('button', { name: 'I use it · 3' })).toBeVisible()
  await expect(practice.getByRole('button', { name: 'Like · 2' })).toHaveCSS('border-radius', '0px')
  await expect(practice.getByRole('button', { name: 'I use it · 3' })).toHaveCSS('border-width', '0px')
  const layout = page.locator('.practice-detail-layout')
  const discussion = page.getByRole('complementary', { name: 'Discussion' })
  await expect(discussion.getByText('A useful reply.')).toBeVisible()
  const layoutBox = await layout.boundingBox()
  const practiceBox = await practice.boundingBox()
  const discussionBox = await discussion.boundingBox()
  expect(layoutBox).not.toBeNull()
  expect(practiceBox).not.toBeNull()
  expect(discussionBox).not.toBeNull()
  if (page.viewportSize()!.width > 760) {
    expect(discussionBox!.x).toBeGreaterThan(practiceBox!.x + practiceBox!.width - 1)
  } else {
    expect(discussionBox!.y).toBeGreaterThan(practiceBox!.y)
  }
})

test('opening feed replies keeps the Practice visible beside the discussion', async ({ page }) => {
  const practiceId = '12345678-1234-1234-1234-123456789abc'
  const replyId = 'abcdefab-1234-1234-1234-123456789abc'
  const body = (text: string) => ({ root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text }] }] } })
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer', displayName: 'Writer', loginAvailable: true } }))
  await page.route('**/api/practices', route => route.fulfill({ json: { items: [{
    id: practiceId, body: body('A useful Practice.'), published_at: '2026-12-07T10:00:00Z', permalink: `/#/practices/${practiceId}`,
    author: { id: 'writer', display_name: 'Writer' }, like_count: 2, use_count: 3, reply_count: 1,
  }], has_more: false } }))
  await page.route(`**/api/practices/${practiceId}`, route => route.fulfill({ json: {
    item: { id: practiceId, body: body('A useful Practice.'), published_at: '2026-12-07T10:00:00Z', permalink: `/#/practices/${practiceId}`, author: { id: 'writer', display_name: 'Writer' } },
    replies: [{ id: replyId, practice_id: practiceId, body: body('A useful reply.'), published_at: '2026-12-07T10:05:00Z', permalink: `/#/practices/${practiceId}?reply=${replyId}`, reply_to_id: null, author: { id: 'reader', display_name: 'Reader' } }],
    child_practices: [],
  } }))
  await page.route(`**/api/practices/${practiceId}/replies`, async route => {
    if (route.request().method() !== 'POST') return route.continue()
    await route.fulfill({ status: 201, json: { item: {
      id: 'new-reply', practice_id: practiceId, body: body('A second reply.'), published_at: '2026-12-07T10:10:00Z',
      permalink: `/#/practices/${practiceId}?reply=new-reply`, reply_to_id: null, author: { id: 'writer', display_name: 'Writer' },
    } } })
  })
  await page.goto('/')
  const practice = page.getByRole('article').filter({ hasText: 'A useful Practice.' })
  await page.getByRole('button', { name: '1 reply' }).click()
  const discussion = page.getByRole('complementary', { name: 'Discussion' })
  await expect(discussion.getByText('A useful reply.')).toBeVisible()
  await expect(practice).toBeVisible()
  const practiceBox = await practice.boundingBox()
  const discussionBox = await discussion.boundingBox()
  expect(practiceBox).not.toBeNull()
  expect(discussionBox).not.toBeNull()
  if (page.viewportSize()!.width > 760) {
    expect(discussionBox!.x).toBeGreaterThan(practiceBox!.x + practiceBox!.width - 1)
  } else {
    expect(discussionBox!.y).toBeGreaterThan(practiceBox!.y)
  }
  await discussion.getByRole('textbox', { name: 'Practice text' }).fill('A second reply.')
  await discussion.getByRole('button', { name: 'Publish reply' }).click()
  await expect(page.getByRole('button', { name: '2 replies' })).toBeVisible()
})
