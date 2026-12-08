import { expect, test } from '@playwright/test'

test('Practice detail keeps reactions in the reading column and opens comments in a half-screen panel', async ({ page }) => {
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

  const practice = page.locator('.practice-detail-content > .practice-card')
  await expect(practice.getByRole('button', { name: 'Like · 2' })).toBeVisible()
  await expect(practice.getByRole('button', { name: 'Use it · 3' })).toBeVisible()
  const useAction = practice.getByRole('button', { name: 'Use it · 3' })
  const replyAction = practice.getByRole('link', { name: 'Reply' })
  await expect(replyAction.locator('svg.lucide-arrow-right')).toBeAttached()
  const useBox = await useAction.boundingBox()
  const replyBox = await replyAction.boundingBox()
  expect(useBox).not.toBeNull()
  expect(replyBox).not.toBeNull()
  expect(Math.abs(useBox!.y - replyBox!.y)).toBeLessThan(2)
  expect(replyBox!.x).toBeGreaterThan(useBox!.x)
  await expect(practice.getByRole('button', { name: 'Like · 2' })).toHaveCSS('border-radius', '0px')
  await expect(practice.getByRole('button', { name: 'Use it · 3' })).toHaveCSS('border-width', '0px')
  const commentAction = practice.getByRole('link', { name: 'Comment · 1' })
  const commentBox = await commentAction.boundingBox()
  const practiceBox = await practice.boundingBox()
  expect(commentBox).not.toBeNull()
  expect(practiceBox).not.toBeNull()
  expect(commentBox!.x + commentBox!.width).toBeLessThanOrEqual(practiceBox!.x + practiceBox!.width + 1)
  expect(commentBox!.y + commentBox!.height).toBeLessThanOrEqual(practiceBox!.y + practiceBox!.height)
  await commentAction.click()
  await expect(page).toHaveURL(/comments=1/)
  const layout = page.locator('.practice-detail-layout')
  const discussion = page.getByRole('complementary', { name: 'Comments' })
  await expect(discussion.getByText('A useful reply.')).toBeVisible()
  await expect(discussion.getByRole('button', { name: 'Edit' })).toHaveCount(0)
  await expect(discussion.getByRole('button', { name: 'Delete' })).toHaveCount(0)
  const layoutBox = await layout.boundingBox()
  const discussionBox = await discussion.boundingBox()
  expect(layoutBox).not.toBeNull()
  expect(practiceBox).not.toBeNull()
  expect(discussionBox).not.toBeNull()
  if (page.viewportSize()!.width > 760) {
    expect(Math.abs(discussionBox!.width - practiceBox!.width)).toBeLessThan(4)
    expect(discussionBox!.x).toBeGreaterThan(practiceBox!.x + practiceBox!.width - 1)
    await discussion.getByRole('button', { name: 'Close comments' }).click()
    await expect(discussion).not.toBeVisible()
    await commentAction.click()
    await expect(discussion).toBeVisible()
  } else {
    expect(discussionBox!.y + discussionBox!.height).toBeCloseTo(page.viewportSize()!.height, 0)
    expect(discussionBox!.height).toBeCloseTo(page.viewportSize()!.height / 2, 0)
    await expect(practice.getByText('A useful Practice.')).toBeInViewport()
    await discussion.getByRole('button', { name: 'Close comments' }).click()
    await expect(discussion).not.toBeInViewport()
    await expect(commentAction).toBeFocused()
  }
})

test('Artifact details split the content and comments into equal desktop columns', async ({ page }) => {
  const artifactId = '32345678-1234-1234-1234-123456789abc'
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer', displayName: 'Writer', loginAvailable: true } }))
  await page.route(`**/api/artifacts/${artifactId}?detail=1`, route => route.fulfill({ json: {
    item: {
      id: artifactId, profileId: 'writer', category: 'skill', title: 'Writing skill', description: 'A small writing helper.',
      instructions: '', createdAt: '2026-12-07T10:00:00Z', published_at: '2026-12-07T10:00:00Z',
      author: { id: 'writer', display_name: 'Writer' }, permalink: `/artifacts/${artifactId}`,
      like_count: 1, use_count: 2, comment_count: 1,
    },
    replies: [{ id: 'cdefabcd-1234-1234-1234-123456789abc', artifact_id: artifactId, body: null, deleted: true,
      published_at: '2026-12-07T10:05:00Z', author: { id: 'reader', display_name: 'Reader' } }],
  } }))
  await page.goto(`/#/artifacts/${artifactId}?edit=1`)
  const artifact = page.locator('.artifact-card')
  const discussion = page.getByRole('complementary', { name: 'Comments' })
  const editSurface = page.locator('.artifact-authoring-section')
  await expect(artifact.getByRole('heading', { name: /Writing skill/ })).toBeVisible()
  await expect(editSurface).toBeVisible()
  if (page.viewportSize()!.width <= 760) await expect(discussion).not.toBeInViewport()
  await artifact.getByRole('link', { name: 'Comment' }).click()
  await expect(page).toHaveURL(/edit=1.*comments=1|comments=1.*edit=1/)
  await expect(discussion.getByRole('button', { name: 'Close comments' })).toBeVisible()
  const artifactBox = await artifact.boundingBox()
  const discussionBox = await discussion.boundingBox()
  expect(artifactBox).not.toBeNull()
  expect(discussionBox).not.toBeNull()
  if (page.viewportSize()!.width > 760) {
    expect(Math.abs(discussionBox!.width - artifactBox!.width)).toBeLessThan(4)
    expect(discussionBox!.x).toBeGreaterThan(artifactBox!.x + artifactBox!.width - 1)
    const editBox = await editSurface.boundingBox()
    expect(editBox).not.toBeNull()
    expect(editBox!.x).toBeCloseTo(artifactBox!.x, 0)
    expect(editBox!.width).toBeCloseTo(artifactBox!.width, 0)
  } else {
    expect(discussionBox!.y + discussionBox!.height).toBeCloseTo(page.viewportSize()!.height, 0)
    expect(discussionBox!.height).toBeCloseTo(page.viewportSize()!.height / 2, 0)
    await expect(artifact.getByRole('heading', { name: /Writing skill/ })).toBeInViewport()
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
  await page.goto('/#/?source=https%3A%2F%2Fgithub.com%2Fwriter%2Frepo')
  const practice = page.locator('.timeline-feed > .practice-card').filter({ hasText: 'A useful Practice.' })
  await expect(practice.getByRole('link', { name: 'Open Practice' })).toHaveAttribute('href', `#/practices/${practiceId}`)
  await page.getByRole('button', { name: 'Comment · 1' }).click()
  const discussion = page.getByRole('complementary', { name: 'Comments' })
  await expect(discussion.getByText('A useful reply.')).toBeVisible()
  await expect(practice).toBeVisible()
  const practiceBox = await practice.boundingBox()
  const discussionBox = await page.locator('.feed-discussion-slot').boundingBox()
  expect(practiceBox).not.toBeNull()
  expect(discussionBox).not.toBeNull()
  if (page.viewportSize()!.width > 760) {
    expect(Math.abs(discussionBox!.width - practiceBox!.width)).toBeLessThan(4)
    expect(discussionBox!.x).toBeGreaterThan(practiceBox!.x + practiceBox!.width - 1)
  } else {
    expect(discussionBox!.y + discussionBox!.height).toBeCloseTo(page.viewportSize()!.height, 0)
    expect(discussionBox!.height).toBeCloseTo(page.viewportSize()!.height / 2, 0)
    await expect(discussion).toBeFocused()
    await expect(discussion).toBeInViewport()
  }
  await discussion.getByRole('button', { name: 'Comment on this' }).click()
  expect(new URL(page.url()).hash).toContain('source=https%3A%2F%2Fgithub.com%2Fwriter%2Frepo')
  await discussion.getByRole('textbox', { name: 'Practice text' }).fill('A second reply.')
  await discussion.getByRole('button', { name: 'Post comment' }).click()
  await expect(page.getByRole('button', { name: 'Comment · 2' })).toBeVisible()
  expect(new URL(page.url()).hash).toContain('source=https%3A%2F%2Fgithub.com%2Fwriter%2Frepo')
})

test('reply target from one Practice is not submitted to another Practice', async ({ page }) => {
  const practiceA = '12345678-1234-1234-1234-123456789abc'
  const practiceB = '22345678-1234-1234-1234-123456789abc'
  const replyA = 'abcdefab-1234-1234-1234-123456789abc'
  const body = (text: string) => ({ root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text }] }] } })
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer', displayName: 'Writer', loginAvailable: true } }))
  await page.route('**/api/practices', route => route.fulfill({ json: { items: [
    { id: practiceA, body: body('Practice A.'), published_at: '2026-12-07T10:00:00Z', permalink: `/#/practices/${practiceA}`, author: { id: 'writer', display_name: 'Writer' }, reply_count: 1 },
    { id: practiceB, body: body('Practice B.'), published_at: '2026-12-07T09:00:00Z', permalink: `/#/practices/${practiceB}`, author: { id: 'writer', display_name: 'Writer' }, reply_count: 0 },
  ], has_more: false } }))
  await page.route(`**/api/practices/${practiceA}`, route => route.fulfill({ json: {
    item: { id: practiceA, body: body('Practice A.'), published_at: '2026-12-07T10:00:00Z', permalink: `/#/practices/${practiceA}`, author: { id: 'writer', display_name: 'Writer' } },
    replies: [{ id: replyA, practice_id: practiceA, body: body('Reply on A.'), published_at: '2026-12-07T10:05:00Z', permalink: `/#/practices/${practiceA}?reply=${replyA}`, reply_to_id: null, author: { id: 'reader', display_name: 'Reader' } }], child_practices: [],
  } }))
  await page.route(`**/api/practices/${practiceB}`, route => route.fulfill({ json: {
    item: { id: practiceB, body: body('Practice B.'), published_at: '2026-12-07T09:00:00Z', permalink: `/#/practices/${practiceB}`, author: { id: 'writer', display_name: 'Writer' } },
    replies: [], child_practices: [],
  } }))
  let postedReply: Record<string, unknown> | undefined
  await page.route(`**/api/practices/${practiceB}/replies`, async route => {
    if (route.request().method() !== 'POST') return route.continue()
    postedReply = route.request().postDataJSON()
    await route.fulfill({ status: 201, json: { item: { id: 'new-reply', practice_id: practiceB, body: body('Reply on B.'), published_at: '2026-12-07T10:10:00Z', permalink: `/#/practices/${practiceB}?reply=new-reply`, reply_to_id: postedReply.reply_to_id ?? null, author: { id: 'writer', display_name: 'Writer' } } } })
  })
  await page.goto('/#/')
  await page.getByRole('button', { name: 'Comment · 1' }).click()
  const firstPanel = page.getByRole('complementary', { name: 'Comments' })
  await firstPanel.getByRole('button', { name: 'Comment on this' }).click()
  await expect(page).toHaveURL(/reply=abcdefab-1234-1234-1234-123456789abc/)
  await firstPanel.getByRole('button', { name: 'Close comments' }).click()
  const secondPractice = page.locator('.timeline-feed > .practice-card').filter({ hasText: 'Practice B.' })
  await secondPractice.getByRole('button', { name: 'Comment' }).click()
  const secondPanel = page.getByRole('complementary', { name: 'Comments' })
  await expect(secondPanel.getByText('Practice B.')).toBeVisible()
  await expect(secondPanel.getByRole('heading', { name: 'Join the discussion' })).toBeVisible()
  await secondPanel.getByRole('textbox', { name: 'Practice text' }).fill('A reply on Practice B.')
  await secondPanel.getByRole('button', { name: 'Post comment' }).click()
  await expect.poll(() => postedReply).toBeDefined()
  expect(postedReply?.reply_to_id).toBeNull()
})
