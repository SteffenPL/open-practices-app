import { describe, expect, it } from 'vitest'
import { preserveAuthoredCitationLabels } from './artifactCitationLabels'

const permalink = '/artifacts/33333333-3333-4333-8333-333333333333'
const citation = (label: string) => ({
  type: 'link', url: permalink, title: 'open-practices:artifact-citation',
  children: [{ type: 'text', text: label, version: 1 }], version: 1,
})

describe('preserveAuthoredCitationLabels', () => {
  it('keeps generated citation prose as authored when the editor refreshed its display label', () => {
    const authored = { root: { type: 'root', children: [{ type: 'paragraph', children: [citation('@ada/skills/old-name')] }] } }
    const refreshed = { root: { type: 'root', children: [{ type: 'paragraph', children: [citation('@ada/skills/new-name')] }] } }
    const persisted = preserveAuthoredCitationLabels(refreshed, authored)
    expect(persisted.root).toMatchObject({ children: [{ children: [{ children: [{ text: '@ada/skills/old-name' }] }] }] })
    expect(refreshed.root).toMatchObject({ children: [{ children: [{ children: [{ text: '@ada/skills/new-name' }] }] }] })
  })

  it('does not rewrite a custom citation label', () => {
    const authored = { root: { children: [{ type: 'paragraph', children: [{ ...citation('my own label'), title: null }] }] } }
    const refreshed = structuredClone(authored)
    expect(preserveAuthoredCitationLabels(refreshed, authored)).toEqual(authored)
  })
})
