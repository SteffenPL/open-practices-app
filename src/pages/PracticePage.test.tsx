import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { PracticePage } from './PracticePage'
import { PublicSessionContext } from '../auth/public-session-context'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

const body = (text: string) => ({ root: { type: 'root', version: 1, children: [{ type: 'paragraph', children: [{ type: 'text', text }] }] } })

describe('Practice discussion', () => {
  it('shows flat replies, targeted reply links, and child Practices with parent navigation', async () => {
    const parentId = '12345678-1234-1234-1234-123456789abc'
    const replyId = 'abcdefab-1234-1234-1234-123456789abc'
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
      item: { id: parentId, body: body('Parent Practice'), published_at: '2026-12-07T10:00:00Z', permalink: `/#/practices/${parentId}`, author: { id: 'p1', display_name: 'Ada' } },
      replies: [{ id: replyId, practice_id: parentId, body: body('First reply'), published_at: '2026-12-07T10:05:00Z', permalink: `/#/practices/${parentId}?reply=${replyId}`, reply_to_id: null, author: { id: 'p2', display_name: 'Lin' } }],
      child_practices: [{ id: '98765432-1234-1234-1234-123456789abc', parent_practice_id: parentId, parent_permalink: `/#/practices/${parentId}`, body: body('A response Practice'), published_at: '2026-12-07T10:06:00Z', permalink: '/#/practices/98765432-1234-1234-1234-123456789abc', author: { id: 'p3', display_name: 'Sam' } }],
    }), { status: 200 }))
    render(<PublicSessionContext.Provider value={{ session: { signedIn: false, loginAvailable: true }, loading: false, refresh: async () => {} }}><MemoryRouter initialEntries={[`/practices/${parentId}?reply=${replyId}`]}><Routes><Route path="/practices/:id" element={<PracticePage />} /></Routes></MemoryRouter></PublicSessionContext.Provider>)
    expect(await screen.findByText('First reply')).toBeTruthy()
    expect(screen.getByRole('complementary', { name: 'Discussion' })).toBeTruthy()
    expect(screen.getByRole('main').querySelector('.practice-detail-layout')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Use in coding session' }).getAttribute('href')).toBe(`/api/practices/${parentId}/context`)
    expect(screen.getByText('Parent Practice')).toBeTruthy()
    expect(screen.getByText('A response Practice')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Link to reply' }).getAttribute('href')).toBe(`/practices/${parentId}?reply=${replyId}`)
    expect(screen.getByRole('button', { name: 'Reply with a practice' })).toBeTruthy()
  })

  it('shows a linked Practice back to its parent', async () => {
    const childId = '98765432-1234-1234-1234-123456789abc'
    const parentId = '12345678-1234-1234-1234-123456789abc'
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
      item: { id: childId, parent_practice_id: parentId, parent_permalink: `/#/practices/${parentId}`, body: body('A child Practice'), published_at: '2026-12-07T10:00:00Z', permalink: `/#/practices/${childId}`, author: { id: 'p1', display_name: 'Ada' } },
      replies: [], child_practices: [],
    }), { status: 200 }))
    render(<PublicSessionContext.Provider value={{ session: { signedIn: false, loginAvailable: true }, loading: false, refresh: async () => {} }}><MemoryRouter initialEntries={[`/practices/${childId}`]}><Routes><Route path="/practices/:id" element={<PracticePage />} /></Routes></MemoryRouter></PublicSessionContext.Provider>)
    expect(await screen.findByText('A child Practice')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'the parent Practice' }).getAttribute('href')).toBe(`/practices/${parentId}`)
  })

  it('shows edit and delete actions only for the signed-in owner', async () => {
    const parentId = '12345678-1234-1234-1234-123456789abc'
    const replyId = 'abcdefab-1234-1234-1234-123456789abc'
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
      item: { id: parentId, body: body('Owner Practice'), published_at: '2026-12-07T10:00:00Z', permalink: `/#/practices/${parentId}`, author: { id: 'p1', display_name: 'Ada' } },
      replies: [{ id: replyId, practice_id: parentId, body: body('Owner reply'), published_at: '2026-12-07T10:05:00Z', permalink: `/#/practices/${parentId}?reply=${replyId}`, reply_to_id: null, author: { id: 'p1', display_name: 'Ada' } }],
      child_practices: [],
    }), { status: 200 }))
    render(<PublicSessionContext.Provider value={{ session: { signedIn: true, loginAvailable: true, profileId: 'p1' }, loading: false, refresh: async () => {} }}><MemoryRouter initialEntries={[`/practices/${parentId}`]}><Routes><Route path="/practices/:id" element={<PracticePage />} /></Routes></MemoryRouter></PublicSessionContext.Provider>)
    expect(await screen.findByText('Owner reply')).toBeTruthy()
    expect(screen.getAllByRole('button', { name: 'Edit' })).toHaveLength(2)
    expect(screen.getAllByRole('button', { name: 'Delete' })).toHaveLength(2)
    fireEvent.click(screen.getAllByRole('button', { name: 'Edit' })[1])
    expect(await screen.findByRole('button', { name: 'Save changes' })).toBeTruthy()
  })
})
