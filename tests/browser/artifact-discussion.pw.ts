import { expect, test } from '@playwright/test'

test('reply to an artifact with a Practice from the unified profile collection', async ({ page }) => {
  const artifactId = '81818181-8181-4181-8181-818181818181'
  let publishedBody: Record<string, unknown> | undefined
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer', displayName: 'Writer' } }))
  await page.route('**/api/profile/writer', route => route.fulfill({ json: { id: 'writer', displayName: 'Writer', githubHandle: null, pictureUrl: null } }))
  await page.route('**/api/profile/writer/practices', route => route.fulfill({ json: { items: [] } }))
  await page.route('**/api/profile/writer/artifacts', route => route.fulfill({ json: { items: [
    { id: artifactId, profileId: 'writer', category: 'skill', title: 'Review a patch', name: 'Review a patch', sourceUrl: 'https://github.com/example/review' },
  ], examples: { skill: [], bundle: [] } } }))
  await page.route(`**/api/artifacts/${artifactId}`, route => route.fulfill({ json: { item: { id: artifactId, title: 'Review a patch', category: 'skill', permalink: `/artifacts/${artifactId}`, removed: false } } }))
  await page.route('**/api/practices', async route => {
    if (route.request().method() === 'GET') {
      await route.fulfill({ json: { items: [], has_more: false } })
      return
    }
    publishedBody = route.request().postDataJSON()
    await route.fulfill({ status: 201, json: { item: {
      id: 'practice-about-review', body: publishedBody.body, published_at: '2026-12-07T12:00:00Z', permalink: '/#/practices/practice-about-review',
      subject: { id: artifactId, title: 'Review a patch', category: 'skill', permalink: `/artifacts/${artifactId}`, removed: false },
      author: { id: 'writer', display_name: 'Writer' },
    } } })
  })

  await page.goto('/#/profile/writer')
  await page.getByRole('tab', { name: 'Practices', exact: true }).click()
  await page.getByRole('link', { name: 'Reply' }).click()
  const aboutLink = page.getByRole('link', { name: 'Review a patch' })
  await expect(aboutLink).toBeVisible()
  await expect(aboutLink).toHaveAttribute('href', `/artifacts/${artifactId}`)
  await page.getByRole('textbox', { name: 'Practice text' }).fill('I use this skill to review changes.')
  await page.getByRole('button', { name: 'Publish practice' }).click()
  await expect.poll(() => publishedBody?.subject_artifact_id).toBe(artifactId)
  await expect(page.getByRole('article').getByText('Reply to', { exact: true })).toBeVisible()
  await expect(page.getByRole('article').getByRole('link', { name: 'Review a patch' })).toHaveAttribute('href', `/artifacts/${artifactId}`)
})

test('preserve the artifact subject through signed-out sign-in entry', async ({ page }) => {
  const artifactId = '81818181-8181-4181-8181-818181818181'
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: false, loginAvailable: true } }))
  await page.route(`**/api/artifacts/${artifactId}`, route => route.fulfill({ json: { item: { id: artifactId, title: 'Review a patch', category: 'skill', permalink: `/artifacts/${artifactId}`, removed: false } } }))
  await page.route(url => url.pathname === `/artifacts/${artifactId}`, route => route.fulfill({ contentType: 'text/html', body: `<main><h1>Review a patch</h1><a href="/#/?about=${artifactId}">Reply</a></main>` }))
  await page.goto(`/artifacts/${artifactId}`)
  await page.getByRole('link', { name: 'Reply' }).click()
  const aboutLink = page.getByRole('link', { name: 'Review a patch' })
  await expect(aboutLink).toBeVisible()
  await expect(page.getByRole('region', { name: 'Write a Practice' }).getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', `/auth/google/start?about=${artifactId}`)
})
