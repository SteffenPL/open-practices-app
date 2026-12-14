import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { PracticePage } from './PracticePage'
import { ArtifactPage } from './ArtifactPage'
import { PublicSessionContext } from '../auth/public-session-context'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

const body = (text: string) => ({ root: { type: 'root', version: 1, children: [{ type: 'paragraph', children: [{ type: 'text', text }] }] } })

describe('Practice discussion', () => {
  it('shows flat comments, targeted comment links, and Practices replying to this one', async () => {
    const parentId = '12345678-1234-1234-1234-123456789abc'
    const replyId = 'abcdefab-1234-1234-1234-123456789abc'
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
      item: { id: parentId, body: body('Parent Practice'), published_at: '2026-12-07T10:00:00Z', permalink: `/#/practices/${parentId}`, author: { id: 'p1', display_name: 'Ada' } },
      replies: [{ id: replyId, practice_id: parentId, body: body('First reply'), published_at: '2026-12-07T10:05:00Z', permalink: `/#/practices/${parentId}?reply=${replyId}`, reply_to_id: null, author: { id: 'p2', display_name: 'Lin' } }],
      child_practices: [{ id: '98765432-1234-1234-1234-123456789abc', parent_practice_id: parentId, parent_permalink: `/#/practices/${parentId}`, body: body('A response Practice'), published_at: '2026-12-07T10:06:00Z', permalink: '/#/practices/98765432-1234-1234-1234-123456789abc', author: { id: 'p3', display_name: 'Sam' } }],
    }), { status: 200 }))
    render(<PublicSessionContext.Provider value={{ session: { signedIn: false, loginAvailable: true }, loading: false, refresh: async () => {} }}><MemoryRouter initialEntries={[`/practices/${parentId}?reply=${replyId}`]}><Routes><Route path="/practices/:id" element={<PracticePage />} /></Routes></MemoryRouter></PublicSessionContext.Provider>)
    expect(await screen.findByText('First reply')).toBeTruthy()
    expect(screen.getByRole('complementary', { name: 'Comments' })).toBeTruthy()
    expect(screen.getByRole('main').querySelector('.practice-detail-layout')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Use in coding session' }).getAttribute('href')).toBe(`/api/practices/${parentId}/context`)
    expect(screen.getAllByText('Parent Practice').length).toBeGreaterThan(0)
    expect(screen.getAllByText('A response Practice').length).toBeGreaterThan(0)
    expect(screen.getByRole('link', { name: 'Link to comment' }).getAttribute('href')).toBe(`/practices/${parentId}?comment=${replyId}`)
    expect(screen.getAllByRole('link', { name: 'Reply' }).length).toBeGreaterThan(0)
  })

  it('shows a linked Practice back to its parent', async () => {
    const childId = '98765432-1234-1234-1234-123456789abc'
    const parentId = '12345678-1234-1234-1234-123456789abc'
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
      item: { id: childId, parent_practice_id: parentId, parent_permalink: `/#/practices/${parentId}`, body: body('A child Practice'), published_at: '2026-12-07T10:00:00Z', permalink: `/#/practices/${childId}`, author: { id: 'p1', display_name: 'Ada' } },
      replies: [], child_practices: [],
    }), { status: 200 }))
    render(<PublicSessionContext.Provider value={{ session: { signedIn: false, loginAvailable: true }, loading: false, refresh: async () => {} }}><MemoryRouter initialEntries={[`/practices/${childId}`]}><Routes><Route path="/practices/:id" element={<PracticePage />} /></Routes></MemoryRouter></PublicSessionContext.Provider>)
    expect((await screen.findAllByText('A child Practice')).length).toBeGreaterThan(0)
    expect(screen.getByRole('link', { name: 'Original Practice' }).getAttribute('href')).toBe(`/practices/${parentId}`)
  })

  it('shows edit and delete actions only for the signed-in owner', async () => {
    const parentId = '12345678-1234-1234-1234-123456789abc'
    const replyId = 'abcdefab-1234-1234-1234-123456789abc'
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
      item: { id: parentId, body: body('Owner Practice'), published_at: new Date().toISOString(), edit_until: new Date(Date.now() + 3600000).toISOString(), permalink: `/#/practices/${parentId}`, author: { id: 'p1', display_name: 'Ada' } },
      replies: [{ id: replyId, practice_id: parentId, body: body('Owner reply'), published_at: new Date().toISOString(), edit_until: new Date(Date.now() + 3600000).toISOString(), permalink: `/#/practices/${parentId}?reply=${replyId}`, reply_to_id: null, author: { id: 'p1', display_name: 'Ada' } }],
      child_practices: [],
    }), { status: 200 }))
    render(<PublicSessionContext.Provider value={{ session: { signedIn: true, loginAvailable: true, profileId: 'p1' }, loading: false, refresh: async () => {} }}><MemoryRouter initialEntries={[`/practices/${parentId}`]}><Routes><Route path="/practices/:id" element={<PracticePage />} /></Routes></MemoryRouter></PublicSessionContext.Provider>)
    expect(await screen.findByText('Owner reply')).toBeTruthy()
    expect(screen.getAllByRole('button', { name: 'Edit' })).toHaveLength(2)
    expect(screen.getAllByRole('button', { name: 'Delete' })).toHaveLength(2)
    fireEvent.click(screen.getAllByRole('button', { name: 'Edit' })[0])
    expect(await screen.findByRole('button', { name: 'Save changes' })).toBeTruthy()
  })
})

describe('artifact discussion', () => {
  it('supports artifact reactions, nested comments, and the comment target', async () => {
    const artifactId = '22345678-1234-4234-8234-123456789abc'
    const commentId = '32345678-1234-4234-8234-123456789abc'
    const body = (text: string) => ({ root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text }] }] } })
    vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
      const url = String(input)
      if (url === `/api/artifacts/${artifactId}?detail=1`) return new Response(JSON.stringify({
        item: { id: artifactId, profileId: 'author', category: 'skill', title: 'Review a patch', description: 'Use for focused reviews.', instructions: JSON.stringify(body('Read the diff.')), published_at: '2026-12-07T10:00:00Z', like_count: 3, liked_by_me: false, use_count: 5, used_by_me: true, comment_count: 1, author: { id: 'author', display_name: 'Ada' } },
        replies: [{ id: commentId, artifact_id: artifactId, body: body('A useful comment.'), published_at: '2026-12-07T10:05:00Z', permalink: `/#/artifacts/${artifactId}?reply=${commentId}`, reply_to_id: null, author: { id: 'reader', display_name: 'Lin' } }],
      }), { status: 200 })
      return new Response('{}', { status: 404 })
    })
    render(<PublicSessionContext.Provider value={{ session: { signedIn: true, loginAvailable: true, profileId: 'reader' }, loading: false, refresh: async () => {} }}><MemoryRouter initialEntries={[`/artifacts/${artifactId}?comments=1`]}><Routes><Route path="/artifacts/:id" element={<ArtifactPage />} /></Routes></MemoryRouter></PublicSessionContext.Provider>)

    expect(await screen.findByRole('link', { name: 'Review a patch' })).toBeTruthy()
    expect(document.querySelector('.artifact-kind-badge.artifact-kind-skill')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Like · 3' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Use it · 5' })).toBeTruthy()
    expect(screen.getByRole('complementary', { name: 'Comments' })).toBeTruthy()
    expect(screen.getByText('A useful comment.')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Comment on this' }))
    expect(await screen.findByRole('heading', { name: 'Reply to comment' })).toBeTruthy()
  })
})
