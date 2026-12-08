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
      const item = { id: 'artifact-id', profileId: 'writer', slug: 'review-a-patch', title: body.title, name: body.title, category: body.category, description: body.description, instructions: body.instructions, sourceUrl: body.sourceUrl || '' }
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
      items = [{ ...items[0], title: body.title, name: body.title, instructions: body.instructions ?? items[0].instructions }]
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
  await expect(page.getByLabel('Title')).toBeVisible()
  await expect(page.getByLabel('When should an agent use this skill?')).toBeVisible()
  await expect(page.getByText('Link GitHub (optional)')).toBeVisible()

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
  await page.goto('/#/bundles')
  await page.getByRole('button', { name: 'New bundle' }).click()
  await page.getByLabel('Title').fill('Prepare a release')
  await page.getByRole('textbox', { name: 'Bundle creation prompt' }).fill('Check the changelog and publish notes.')
  await page.getByRole('button', { name: 'Publish artifact' }).click()
  await expect(page.getByText('Prepare a release')).toBeVisible()
  await page.getByRole('link', { name: 'Edit' }).click()
  await page.getByLabel('Title').fill('Prepare a careful release')
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByText('Prepare a careful release')).toBeVisible()
})

test('authoring keeps a GitHub source draft after temporary verification failure', async ({ page }) => {
  await installAuthoringMocks(page, true)
  await page.goto('/#/profile/writer')
  await page.getByRole('tab', { name: 'Skills', exact: true }).click()
  await page.getByRole('button', { name: 'New skill' }).click()
  await page.getByLabel('Title').fill('Review a patch')
  await expect(page.getByText('Link GitHub (optional)')).toBeVisible()
  await expect(page.getByLabel('Public repository or folder URL')).toBeHidden()
  await page.getByLabel('When should an agent use this skill?').fill('When reviewing code changes')
  await page.getByText('Link GitHub (optional)').click()
  await page.getByLabel('Public repository or folder URL').fill('https://github.com/example/skills/tree/main/review')
  await expect(page.getByText('Agents use GitHub first for the current version. Put human documentation in open-practices.md or README.md.')).toBeVisible()
  const editor = page.getByRole('textbox', { name: 'Instructions for the agent' })
  await editor.fill('Review the diff and report actionable findings.')
  await page.getByRole('button', { name: 'Publish artifact' }).click()
  await expect(page.getByRole('alert')).toContainText('Retry')
  await expect(editor).toContainText('Review the diff and report actionable findings.')
  await expect(page.getByLabel('Public repository or folder URL')).toHaveValue('https://github.com/example/skills/tree/main/review')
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
  await page.getByLabel('Title').fill('Review a patch')
  await page.getByLabel('When should an agent use this skill?').fill('When reviewing code changes')
  await page.getByRole('textbox', { name: 'Instructions for the agent' }).fill('Review the diff and report actionable findings.')
  await page.getByRole('button', { name: 'Publish artifact' }).click()
  await expect(page.getByText('Review a patch')).toBeVisible()
  await page.route('**/artifacts/artifact-id?download=1', route => route.fulfill({ status: 200, headers: { 'content-type': 'text/markdown; charset=utf-8', 'content-disposition': 'attachment; filename="SKILL.md"' }, body: '---\nname: review-a-patch\n---\n' }))
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Download SKILL.md' }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe('SKILL.md')
})
