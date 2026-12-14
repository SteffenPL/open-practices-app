import { expect, test } from '@playwright/test'

async function installAuthoringMocks(page: import('@playwright/test').Page, failFirstSourceSave = false) {
  let items: Array<Record<string, unknown>> = []
  await page.route('**/auth/session', route => route.fulfill({ json: { signedIn: true, profileId: 'writer', displayName: 'Writer' } }))
  await page.route('**/api/profile/writer', route => route.fulfill({ json: { id: 'writer', displayName: 'Writer', githubHandle: null, pictureUrl: null } }))
  await page.route('**/api/profile/writer/practices', route => route.fulfill({ json: { items: [] } }))
  await page.route('**/api/profile/writer/artifacts', route => route.fulfill({ json: { items, examples: { skill: [{ name: 'Example skills', url: 'https://github.com/example/skills' }], bundle: [{ name: 'Example bundle', url: 'https://github.com/example/bundle' }] } } }))
  await page.route('**/api/artifacts**', async route => {
    const request = route.request()
    if (request.method() === 'POST') {
      const body = request.postDataJSON()
      if (body.sourceUrl && failFirstSourceSave) {
        failFirstSourceSave = false
        await route.fulfill({ status: 400, json: { error: 'GitHub could not verify this source right now. Retry in a moment.' } })
        return
      }
      const item = { id: 'artifact-id', profileId: 'writer', slug: 'review-a-patch', title: body.title, name: body.title, category: body.category, description: body.description, readerDescription: body.readerDescription, instructions: body.instructions, sourceUrl: body.sourceUrl || '' }
      items = [item]
      await route.fulfill({ status: 201, json: { item } })
    } else if (request.method() === 'GET') {
      if (new URL(request.url()).searchParams.has('category')) {
        return route.fulfill({ json: { items: items.map(item => ({ ...item, author: { id: 'writer', display_name: 'Writer' } })) } })
      }
      const item = items[0]
      await route.fulfill({ json: { item: { ...item, author: { id: 'writer', display_name: 'Writer' }, viewer_can_edit: true }, replies: [] } })
    } else if (request.method() === 'PATCH') {
      const body = request.postDataJSON()
      items = [{ ...items[0], title: body.title, name: body.title, readerDescription: body.readerDescription, instructions: body.instructions ?? items[0].instructions }]
      await route.fulfill({ json: { item: { id: 'artifact-id', slug: 'review-a-patch', title: body.title, category: items[0].category } } })
    } else if (request.method() === 'DELETE') {
      items = []
      await route.fulfill({ json: { deleted: true } })
    } else await route.fulfill({ json: { item: {} } })
  })
}

test('Skill and Bundle composers keep only the fields needed to publish', async ({ page }) => {
  await installAuthoringMocks(page)
  await page.goto('/#/profile/writer')

  await page.getByRole('tab', { name: 'Practices', exact: true }).click()
  await expect(page.getByText('Write reusable instructions for an agent, with an optional public source repository.')).toBeHidden()
  await page.getByRole('tab', { name: 'Skills', exact: true }).click()
  await page.getByRole('button', { name: 'New skill' }).click()
  await expect(page.getByRole('heading', { name: 'Instructions for the agent' })).toHaveCount(1)
  await expect(page.getByRole('heading', { name: 'New Skill' })).toHaveCount(0)
  await expect(page.getByLabel('Source URL (optional)')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Load from URL' })).toBeVisible()
  await expect(page.getByLabel('Title')).toBeVisible()
  await expect(page.getByLabel('When should an agent use this Skill?')).toBeVisible()
  await expect(page.getByRole('textbox', { name: 'Instructions for the agent' })).toBeVisible()

  await page.getByRole('button', { name: 'Cancel' }).click()
  await expect(page.getByRole('button', { name: 'New bundle' })).toHaveCount(0)
  await page.getByRole('tab', { name: 'Bundles', exact: true }).click()
  await page.getByRole('button', { name: 'New bundle' }).click()
  await expect(page.getByRole('heading', { name: 'How should an agent recreate this bundle?' })).toHaveCount(1)
  await expect(page.getByRole('heading', { name: 'New Bundle' })).toHaveCount(0)
  await expect(page.getByLabel('Title')).toBeVisible()
  await expect(page.getByLabel('When should an agent use this skill?')).toHaveCount(0)
  await expect(page.getByText('Link GitHub (optional)')).toBeVisible()
})

test('author can create and edit a Bundle', async ({ page }) => {
  await installAuthoringMocks(page)
  await page.goto('/#/feed?type=bundle')
  await page.getByRole('button', { name: 'New Bundle', exact: true }).click()
  await page.getByLabel('Description (optional)', { exact: true }).fill('The steps our team uses before publishing.')
  await page.getByLabel('Title').fill('Prepare a release')
  await page.getByRole('textbox', { name: 'Bundle creation prompt' }).fill('Check the changelog and publish notes.')
  await page.getByRole('button', { name: 'Publish artifact' }).click()
  await expect(page.getByText('Prepare a release')).toBeVisible()
  await page.getByRole('link', { name: 'Edit' }).click()
  await expect(page.getByLabel('Description (optional)', { exact: true })).toHaveValue('The steps our team uses before publishing.')
  await page.getByLabel('Title').fill('Prepare a careful release')
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByText('Prepare a careful release')).toBeVisible()
})

test('Bundle can link existing Practices and clears selections when starting another', async ({ page }) => {
  await installAuthoringMocks(page)
  await page.route('**/api/profile/writer/practices', route => route.fulfill({ json: { items: [{
    id: 'practice-a', body: { root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text: 'Review the whole change.' }] }] } }, published_at: '2026-01-02T00:00:00Z',
  }] } }))
  let publishedIds: string[] = []
  await page.route('**/api/artifacts', async route => {
    if (route.request().method() === 'POST' && route.request().postDataJSON().category === 'bundle') publishedIds = route.request().postDataJSON().practiceIds
    await route.fallback()
  })
  await page.goto('/#/feed?type=bundle')
  await page.getByRole('button', { name: 'New Bundle', exact: true }).click()
  await page.getByText('Add existing Practices').click()
  await page.getByLabel('Review the whole change.').check()
  await page.getByLabel('Title').fill('Review setup')
  await page.getByRole('textbox', { name: 'Bundle creation prompt' }).fill('Use the review workflow.')
  await page.getByRole('button', { name: 'Publish artifact' }).click()
  await expect.poll(() => publishedIds).toEqual(['practice-a'])
  await page.getByRole('button', { name: 'New Bundle', exact: true }).click()
  await page.getByText('Add existing Practices').click()
  await expect(page.getByLabel('Review the whole change.')).not.toBeChecked()
})

test('Skill authoring previews GitHub candidates and keeps matched listings visible', async ({ page }) => {
  await installAuthoringMocks(page)
  let publishedSource = ''
  await page.route('**/api/artifact-source-preview', route => {
    const sourceUrl = route.request().postDataJSON().sourceUrl
    const candidates = sourceUrl.includes('other-tools')
      ? [{ sourceUrl: 'https://github.com/example/other-tools/blob/main/SKILL.md', title: 'New source', description: 'Use for a different workflow.', instructionsMarkdown: 'Instructions from the second URL.' }]
      : [
        { sourceUrl: 'https://github.com/example/tools/blob/main/skills/review/SKILL.md', title: 'Review', description: 'Use for code reviews.',
          instructionsMarkdown: '---\\nname: Review\\n---\\nReview the complete diff.', existingItems: [{ id: 'listed-skill', title: 'Review already listed', permalink: '/artifacts/listed-skill' }] },
        { sourceUrl: 'https://github.com/example/tools/blob/main/skills/test/SKILL.md', title: 'Test', description: 'Use for tests.' },
      ]
    return route.fulfill({ json: { kind: 'github', candidates } })
  })
  await page.route('**/api/artifacts', async route => {
    if (route.request().method() === 'POST') publishedSource = route.request().postDataJSON().sourceUrl
    await route.fallback()
  })
  await page.goto('/#/profile/writer')
  await page.getByRole('tab', { name: 'Skills', exact: true }).click()
  await page.getByRole('button', { name: 'New skill' }).click()
  const instructions = page.getByRole('textbox', { name: 'Instructions for the agent' })
  await page.getByLabel('Description (optional)', { exact: true }).fill('For teams preparing their first review.')
  await instructions.fill('Keep this text while the source metadata loads.')
  await page.getByLabel('Source URL (optional)').fill('https://github.com/example/tools')
  await page.getByRole('button', { name: 'Load from URL' }).click()
  await expect(page.getByText('Select the Skill to publish.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Publish artifact' })).toBeDisabled()
  await expect(page.getByText('Use for code reviews.')).toBeVisible()
  await page.getByRole('button', { name: 'Review', exact: true }).click()
  await expect(page.getByLabel('Title')).toHaveValue('Review')
  await expect(page.getByLabel('When should an agent use this Skill?')).toHaveValue('Use for code reviews.')
  await expect(page.getByText('Preview detected instructions')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Review already listed' })).toBeVisible()
  await expect(page.getByLabel('Description (optional)', { exact: true })).toHaveValue('For teams preparing their first review.')
  await expect(instructions).toHaveText('Keep this text while the source metadata loads.')
  await page.getByLabel('Source URL (optional)').fill('https://github.com/example/other-tools')
  await page.getByRole('button', { name: 'Load from URL' }).click()
  await expect(page.getByLabel('Title')).toHaveValue('New source')
  await expect(page.getByLabel('When should an agent use this Skill?')).toHaveValue('Use for a different workflow.')
  await expect(page.getByLabel('Description (optional)', { exact: true })).toHaveValue('For teams preparing their first review.')
  await expect(instructions).toHaveText('Keep this text while the source metadata loads.')
  await page.getByRole('button', { name: 'Publish artifact' }).click()
  await expect.poll(() => publishedSource).toBe('https://github.com/example/other-tools/blob/main/SKILL.md')
})

test('pasting an existing Skill permalink offers edit and prelinked citation actions', async ({ page }) => {
  await installAuthoringMocks(page)
  await page.route('**/api/artifact-source-preview', route => route.fulfill({ json: { kind: 'artifact', item: {
    id: 'existing-skill', profileId: 'writer', category: 'skill', title: 'Existing Skill', permalink: '/artifacts/existing-skill', viewer_can_edit: true,
    author: { id: 'writer', display_name: 'Writer' }, sourceUrl: 'https://github.com/example/skill/tree/main/skill',
  } } }))
  await page.goto('/#/profile/writer')
  await page.getByRole('tab', { name: 'Skills', exact: true }).click()
  await page.getByRole('button', { name: 'New skill' }).click()
  await page.getByLabel('Source URL (optional)').fill('https://open-practices.exe.xyz/artifacts/existing-skill')
  await page.getByRole('button', { name: 'Load from URL' }).click()
  await expect(page.getByRole('link', { name: 'Edit this Skill' })).toHaveAttribute('href', '#/artifacts/existing-skill?edit=1')
  await expect(page.getByRole('link', { name: 'Cite this Skill in a Practice' })).toHaveAttribute('href', '#/?about=existing-skill')
  await expect(page.getByRole('button', { name: 'Publish artifact' })).toBeDisabled()
  await page.getByLabel('Source URL (optional)').fill('')
  await expect(page.getByRole('button', { name: 'Publish artifact' })).toBeEnabled()
})

test('authoring keeps a GitHub source draft after temporary verification failure', async ({ page }) => {
  await installAuthoringMocks(page, true)
  await page.goto('/#/profile/writer')
  await page.getByRole('tab', { name: 'Skills', exact: true }).click()
  await page.getByRole('button', { name: 'New skill' }).click()
  await page.getByLabel('Title').fill('Review a patch')
  await page.getByLabel('When should an agent use this Skill?').fill('When reviewing code changes')
  await page.getByLabel('Source URL (optional)').fill('https://github.com/example/skills/tree/main/review')
  const editor = page.getByRole('textbox', { name: 'Instructions for the agent' })
  await editor.fill('Review the diff and report actionable findings.')
  await page.getByRole('button', { name: 'Publish artifact' }).click()
  await expect(page.getByRole('alert')).toContainText('Retry')
  await expect(editor).toContainText('Review the diff and report actionable findings.')
  await expect(page.getByLabel('Source URL (optional)')).toHaveValue('https://github.com/example/skills/tree/main/review')
  await page.getByRole('button', { name: 'Publish artifact' }).click()
  await expect(page.getByText('Review a patch')).toBeVisible()
  await page.getByRole('link', { name: 'Edit' }).click()
  await expect(page.getByRole('textbox', { name: 'Instructions for the agent' })).toContainText('Review the diff and report actionable findings.')
  await page.getByLabel('Title').fill('Review a pull request')
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByText('Review a pull request')).toBeVisible()
  page.on('dialog', dialog => dialog.accept())
  await page.getByRole('button', { name: 'Delete' }).click()
  await expect(page.getByText('Review a pull request')).toHaveCount(0)
})

test('author can download a text-only Skill as SKILL.md', async ({ page }) => {
  await installAuthoringMocks(page)
  await page.goto('/#/profile/writer')
  await page.getByRole('tab', { name: 'Skills', exact: true }).click()
  await page.getByRole('button', { name: 'New skill' }).click()
  await expect(page.getByLabel('Source URL (optional)')).toBeVisible()
  await page.getByLabel('Title').fill('Review a patch')
  await page.getByLabel('When should an agent use this Skill?').fill('When reviewing code changes')
  await page.getByRole('textbox', { name: 'Instructions for the agent' }).fill('Review the diff and report actionable findings.')
  await page.getByRole('button', { name: 'Publish artifact' }).click()
  await expect(page.getByText('Review a patch')).toBeVisible()
  await page.route('**/artifacts/artifact-id?download=1', route => route.fulfill({ status: 200, headers: { 'content-type': 'text/markdown; charset=utf-8', 'content-disposition': 'attachment; filename="SKILL.md"' }, body: '---\nname: review-a-patch\n---\n' }))
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Download SKILL.md' }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe('SKILL.md')
})
