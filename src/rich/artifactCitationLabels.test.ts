import { describe, expect, it } from 'vitest'
import { preserveAuthoredCitationLabels, type EditorCitationSnapshot } from './artifactCitationLabels'

const id = '33333333-3333-4333-8333-333333333333'
const permalink = `/artifacts/${id}`
const citation = (label: string) => ({
  type: 'link', url: permalink, title: 'open-practices:artifact-citation',
  children: [{ type: 'text', text: label, version: 1 }],
})
const body = (...links: ReturnType<typeof citation>[]) => ({ root: { type: 'root', children: [{ type: 'paragraph', children: links }] } })

describe('preserveAuthoredCitationLabels', () => {
  it('keeps the authored label tied to a surviving link after an earlier same-artifact mention is deleted', () => {
    const persisted = preserveAuthoredCitationLabels(body(citation('@ada/skills/new-name')), [
      { id, title: 'open-practices:artifact-citation', label: '@ada/skills/new-name', authoredLabel: '@ada/skills/second-old-name' },
    ])
    expect(persisted.root).toMatchObject({ children: [{ children: [{ children: [{ text: '@ada/skills/second-old-name' }] }] }] })
  })

  it('preserves each authored label when multiple same-artifact mentions remain', () => {
    const links: EditorCitationSnapshot[] = [
      { id, title: 'open-practices:artifact-citation', label: '@ada/skills/new-name', authoredLabel: '@ada/skills/first-old-name' },
      { id, title: 'open-practices:artifact-citation', label: '@ada/skills/new-name', authoredLabel: '@ada/skills/second-old-name' },
    ]
    const persisted = preserveAuthoredCitationLabels(body(citation('@ada/skills/new-name'), citation('@ada/skills/new-name')), links)
    expect(persisted.root).toMatchObject({ children: [{ children: [{ children: [{ text: '@ada/skills/first-old-name' }] }, { children: [{ text: '@ada/skills/second-old-name' }] }] }] })
  })

  it('does not rewrite a custom label', () => {
    const custom = { type: 'link', url: permalink, title: null, children: [{ type: 'text', text: 'my own label' }] }
    const persisted = preserveAuthoredCitationLabels({ root: { children: [{ type: 'paragraph', children: [custom] }] } }, [
      { id, title: null, label: 'my own label', authoredLabel: undefined },
    ])
    expect(persisted.root).toMatchObject({ children: [{ children: [{ children: [{ text: 'my own label' }] }] }] })
  })
})
