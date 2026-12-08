import { describe, expect, it } from 'vitest'
import { createPreviewDataSource } from './app-data-source'
import { createPreviewPractice } from '../pages/feed-preview-fixtures'

describe('preview global data routes', () => {
  it('serves global Skill and Bundle card collections', async () => {
    const source = createPreviewDataSource()
    const skills = await source.request('/api/artifacts?category=skill')
    const bundles = await source.request('/api/artifacts?category=bundle')
    expect((await skills.json()).items.map((item: { category: string; title: string }) => [item.category, item.title]))
      .toEqual([['skill', 'Reviewing a small pull request']])
    expect((await bundles.json()).items.map((item: { category: string; title: string }) => [item.category, item.title]))
      .toEqual([['bundle', 'Review toolkit']])
  })

  it('serializes artifact instructions in cards and details like the production API', async () => {
    const source = createPreviewDataSource()
    const cards = await source.request('/api/artifacts?category=skill')
    const card = (await cards.json()).items[0]
    expect(typeof card.instructions).toBe('string')
    expect(JSON.parse(card.instructions).root.children[0].children[0].text).toContain('edge cases')
    const detailResponse = await source.request(`/api/artifacts/${card.id}?detail=1`)
    const detail = await detailResponse.json()
    expect(typeof detail.item.instructions).toBe('string')
    expect(JSON.parse(detail.item.instructions).root.children[0].children[0].text).toContain('edge cases')
  })

  it('searches Practice, comment, Skill and Bundle text and keeps exact URL mode', async () => {
    const source = createPreviewDataSource()
    const practices = await source.request('/api/search?q=focused+on+correctness')
    expect((await practices.json()).practices).toHaveLength(1)
    const comments = await source.request('/api/search?q=test+command')
    expect((await comments.json()).replies).toHaveLength(1)
    const artifacts = await source.request('/api/search?q=edge+cases')
    expect((await artifacts.json()).listings.map((item: { category: string }) => item.category)).toEqual(['skill'])
    const exactSource = createPreviewDataSource()
    const practice = createPreviewPractice({ root: { children: [{ children: [{ type: 'link', url: 'https://example.org/review-guide' }] }] } })
    // Publish into the preview source so the destination route exercises the same local collection.
    await exactSource.request('/api/practices', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ body: practice.body }) })
    const exact = await exactSource.request('/api/search?url=https%3A%2F%2Fexample.org%2Freview-guide')
    expect((await exact.json()).practices).toHaveLength(1)
    const invalid = await exactSource.request('/api/search?url=https%3A%2F%2F')
    expect(await invalid.json()).toEqual({ practices: [], replies: [], listings: [] })
  })
})
