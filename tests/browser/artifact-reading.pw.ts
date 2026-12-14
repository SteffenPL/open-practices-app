import { expect, test } from '@playwright/test'

const profileId = '22222222-2222-4222-8222-222222222222'
const artifactId = '33333333-3333-4333-8333-333333333333'

function artifactDocument() {
  return `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/src/theme.css"><link rel="stylesheet" href="/artifact.css"><body><header class="artifact-site-header"><a href="/">Open Practices</a></header><main class="artifact-main"><article class="artifact-document"><p class="artifact-byline">By <a href="/#/profile/${profileId}">Ada</a></p><h1>Review a patch</h1><p class="artifact-reader-description">Review code carefully.</p><div data-artifact-metadata data-category="skill" data-permalink="/artifacts/${artifactId}" data-short-path="/u/ada/skills/review-a-patch" data-source-url="https://github.com/ada/skills" data-has-reader-description="true"></div><script type="module" src="/src/public-search.js"></script><section class="artifact-practices"><h2>Practices about this</h2><ul><li class="artifact-practice-entry"><a href="/#/practices/practice-one">Practice</a> · Ada · <time>2026-12-01</time></li></ul></section></article></main></body></html>`
}

function artifactCollection() {
  return `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/src/theme.css"><link rel="stylesheet" href="/artifact.css"><body><header class="artifact-site-header"><a href="/">Open Practices</a></header><main class="artifact-main"><h1>Ada’s Skills</h1><ul class="artifact-list"><li class="artifact-list-entry"><h2><a href="/u/ada/skills/review-a-patch">Review a patch</a></h2><p>By Ada</p><p>Source: <a href="https://github.com/ada/skills">ada/skills</a></p></li></ul></main></body></html>`
}

test('signed-out artifact collections and pages use the Practice reading column', async ({ page }) => {
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write'])
  await page.route(`**/u/ada/skills`, route => route.fulfill({ status: 200, contentType: 'text/html', body: artifactCollection() }))
  await page.route(`**/u/ada/skills/review-a-patch`, route => route.fulfill({ status: 200, contentType: 'text/html', body: artifactDocument() }))
  await page.route(`**/artifacts/${artifactId}`, route => route.fulfill({ status: 200, contentType: 'text/html', body: artifactDocument() }))

  await page.goto(`/u/ada/skills`)
  await expect(page.getByRole('heading', { name: 'Ada’s Skills' })).toBeVisible()
  await page.getByRole('link', { name: 'Review a patch' }).click()
  await expect(page).toHaveURL(new RegExp(`/u/ada/skills/review-a-patch$`))
  const main = page.locator('.artifact-main')
  await expect.poll(() => main.evaluate(element => getComputedStyle(element).maxWidth)).toBe('680px')
  await expect(page.getByRole('button', { name: 'Skill instructions' })).toHaveAttribute('aria-expanded', 'false')
  await page.getByRole('button', { name: 'Copy prompt' }).click()
  await expect(page.getByRole('status')).toHaveText('Copied.')
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(`Use the Skill at ${new URL(page.url()).origin}/u/ada/skills/review-a-patch`)

  const geometry = await main.evaluate(element => ({
    width: element.getBoundingClientRect().width,
    maxWidth: getComputedStyle(element).maxWidth,
    background: getComputedStyle(document.body).backgroundColor,
    overflow: document.documentElement.scrollWidth > window.innerWidth,
    cardRadius: getComputedStyle(document.querySelector('.artifact-document')!).borderRadius,
  }))
  expect(geometry.width).toBeLessThanOrEqual(page.viewportSize()!.width > 760 ? 680 : page.viewportSize()!.width - 32)
  expect(geometry.background).toBe('rgb(255, 255, 255)')
  expect(geometry.cardRadius).toBe('0px')
  expect(geometry.overflow).toBe(false)
  if (page.viewportSize()!.width > 760) expect(geometry.width).toBeLessThanOrEqual(680)
})

test('GitHub-backed Skills copy their exact SKILL.md URL as the usage prompt', async ({ page }) => {
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write'])
  const source = 'https://github.com/ito-works/jimemo/blob/main/skill/SKILL.md'
  const document = artifactDocument().replace('https://github.com/ada/skills', source)
  await page.route(`**/artifacts/${artifactId}`, route => route.fulfill({ status: 200, contentType: 'text/html', body: document }))
  await page.goto(`/artifacts/${artifactId}`)
  await page.getByRole('button', { name: 'Copy prompt' }).click()
  await expect(page.getByRole('status')).toHaveText('Copied.')
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(`Use the skill at ${source}`)
})

test('instructions expand on demand, stay cached for the mount, and retry after failure', async ({ page }) => {
  let attempts = 0
  const fragment = '<section class="artifact-instructions"><h2>Agent instructions</h2><p>Use the review checklist.</p></section>'
  await page.route(`**/artifacts/${artifactId}**`, async route => {
    const requestUrl = new URL(route.request().url())
    if (requestUrl.searchParams.get('view') === 'instructions') {
      attempts += 1
      if (attempts === 1) return route.fulfill({ status: 503, contentType: 'text/plain', body: 'Unavailable' })
      return route.fulfill({ status: 200, contentType: 'text/html; charset=utf-8', body: fragment })
    }
    return route.fulfill({ status: 200, contentType: 'text/html', body: artifactDocument().replace('data-has-reader-description="true"', 'data-has-reader-description="false"') })
  })
  await page.goto(`/artifacts/${artifactId}`)
  const disclosure = page.getByRole('button', { name: 'Skill instructions' })
  await expect(disclosure).toHaveAttribute('aria-expanded', 'true')
  await expect(page.getByRole('alert')).toContainText('Instructions could not be loaded')
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByText('Use the review checklist.')).toBeVisible()
  await expect.poll(() => attempts).toBe(2)
  await disclosure.click()
  await expect(disclosure).toHaveAttribute('aria-expanded', 'false')
  await disclosure.click()
  await expect(page.getByText('Use the review checklist.')).toBeVisible()
  expect(attempts).toBe(2)
})

test('in-profile artifact entries use simple rows and retain the needed actions', async ({ page }) => {
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId } }))
  await page.route(`**/api/profile/${profileId}`, route => route.fulfill({ json: { id: profileId, displayName: 'Ada', githubHandle: null, pictureUrl: null } }))
  await page.route(`**/api/profile/${profileId}/practices`, route => route.fulfill({ json: { items: [] } }))
  await page.route(`**/api/profile/${profileId}/artifacts`, route => route.fulfill({ json: { items: [{
    id: artifactId, profileId, category: 'skill', title: 'Review a patch', name: 'Review a patch', slug: 'review-a-patch',
    sourceUrl: 'https://github.com/ada/skills', githubOwner: 'ada', githubRepo: 'skills', githubFolder: '',
    readerDescription: 'Review code changes carefully.', instructions: '', author: { id: profileId, display_name: 'Ada' },
  }], examples: { skill: [], bundle: [] } } }))

  await page.goto(`/#/profile/${profileId}`)
  await page.getByRole('tab', { name: 'Skills', exact: true }).click()
  const entry = page.locator('.artifact-card')
  await expect(entry.getByRole('link', { name: 'Review a patch' })).toHaveAttribute('href', `/artifacts/${artifactId}`)
  await expect(entry.getByText('Skill', { exact: true })).toBeVisible()
  await expect(entry.getByRole('link', { name: 'Reply' })).toHaveAttribute('href', `#/?about=${artifactId}`)
  await expect(entry.getByRole('link', { name: 'Open artifact' })).toHaveCount(0)
  const badge = entry.getByText('Skill', { exact: true })
  const title = entry.getByRole('link', { name: 'Review a patch' })
  const badgePrecedesTitle = await title.evaluate(element => {
    const priorBadge = element.closest('.artifact-card')?.querySelector('.artifact-kind-badge')
    return Boolean(priorBadge && (priorBadge.compareDocumentPosition(element) & Node.DOCUMENT_POSITION_FOLLOWING))
  })
  expect(badgePrecedesTitle).toBe(true)
  for (const width of [390, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
    await expect(badge).toBeVisible()
    await expect(title).toBeVisible()
  }
  await expect(entry.getByRole('link', { name: 'Edit' })).toBeVisible()
  await expect(entry.getByRole('button', { name: 'Delete' })).toBeVisible()
  await expect(entry.getByRole('button', { name: /^Like/ })).toBeVisible()
  await expect(entry.getByRole('button', { name: /^Use it/ })).toBeVisible()
  const commentBox = await entry.getByRole('link', { name: 'Comment' }).boundingBox()
  const entryBox = await entry.boundingBox()
  expect(commentBox).not.toBeNull()
  expect(entryBox).not.toBeNull()
  expect(entryBox!.y + entryBox!.height - (commentBox!.y + commentBox!.height)).toBeLessThan(20)
  const actionBox = await entry.getByRole('link', { name: 'Edit' }).boundingBox()
  const titleBox = await title.boundingBox()
  expect(actionBox).not.toBeNull()
  expect(titleBox).not.toBeNull()
  expect(actionBox!.y).toBeLessThanOrEqual(titleBox!.y + 4)
  const style = await entry.evaluate(element => ({
    border: getComputedStyle(element).borderTopWidth,
    radius: getComputedStyle(element).borderRadius,
  }))
  expect(style.border).toBe('0px')
  expect(style.radius).toBe('0px')
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
})

test('global Skills and Bundles directories show shared artifact cards responsively', async ({ page }) => {
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write'])
  await page.route('**/api/artifacts?category=skill', route => route.fulfill({ json: { items: [{
    id: artifactId, profileId, category: 'skill', shortPath: '/u/ada/skills/review-a-patch', title: 'Review a patch', name: 'Review a patch', slug: 'review-a-patch',
    sourceUrl: 'https://github.com/ada/skills', githubOwner: 'ada', githubRepo: 'skills', githubFolder: '',
    description: 'Review code changes carefully.', instructions: '', author: { id: profileId, display_name: 'Ada' },
  }] } }))
  await page.route('**/api/artifacts?category=bundle', route => route.fulfill({ json: { items: [{
    id: artifactId, profileId, category: 'bundle', title: 'Release workflow', name: 'Release workflow', slug: 'release-workflow',
    instructions: JSON.stringify({ root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text: 'Prepare release notes.' }] }] } }),
    author: { id: profileId, display_name: 'Ada' },
  }] } }))

  await page.goto('/#/skills')
  await expect(page.getByRole('heading', { name: 'Feed' })).toBeVisible()
  await expect(page).toHaveURL(/#\/feed\?type=skill$/)
  await expect(page.getByRole('navigation', { name: 'Filter feed by type' }).getByRole('link', { name: 'Skills' })).toHaveAttribute('aria-current', 'page')
  const skill = page.locator('.artifact-card')
  await expect(skill.getByText('Skill', { exact: true })).toBeVisible()
  await expect(skill.getByRole('link', { name: 'Review a patch' })).toHaveAttribute('href', `/artifacts/${artifactId}`)
  await expect(skill.getByRole('button', { name: 'Copy prompt' })).toBeVisible()
  for (const width of [390, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  }

  await page.goto('/#/bundles')
  await expect(page.getByRole('heading', { name: 'Feed' })).toBeVisible()
  await expect(page).toHaveURL(/#\/feed\?type=bundle$/)
  await expect(page.getByRole('navigation', { name: 'Filter feed by type' }).getByRole('link', { name: 'Bundles' })).toHaveAttribute('aria-current', 'page')
  const bundle = page.locator('.artifact-card')
  await expect(bundle.getByText('Bundle', { exact: true })).toBeVisible()
  await bundle.getByRole('button', { name: 'Copy prompt' }).click()
  await expect(page.getByRole('status')).toHaveText('Copied.')
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain(`Follow the Bundle setup at ${new URL(page.url()).origin}/artifacts/${artifactId}`)
  await expect(page.getByRole('link', { name: 'Release workflow' })).toHaveAttribute('href', `/artifacts/${artifactId}`)
})

test('global directory refreshes its empty state after the last artifact is deleted', async ({ page }) => {
  let items: Array<Record<string, unknown>> = [{
    id: artifactId, profileId, category: 'skill', title: 'Review a patch', name: 'Review a patch',
    author: { id: profileId, display_name: 'Ada' },
  }]
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId } }))
  await page.route('**/api/artifacts?category=skill', route => route.fulfill({ json: { items } }))
  await page.route(`**/api/artifacts/${artifactId}`, async route => {
    if (route.request().method() === 'DELETE') {
      items = []
      await route.fulfill({ json: { deleted: true } })
    } else await route.fulfill({ json: { item: items[0] || null } })
  })
  page.on('dialog', dialog => dialog.accept())

  await page.goto('/#/skills')
  await expect(page.getByRole('heading', { name: 'Feed' })).toBeVisible()
  await expect(page).toHaveURL(/#\/feed\?type=skill$/)
  await expect(page.locator('.artifact-card')).toHaveCount(1)
  await page.getByRole('button', { name: 'Delete' }).click()
  await expect(page.getByText('No skills published yet.')).toBeVisible()
  await expect(page.locator('.artifact-card')).toHaveCount(0)
})
