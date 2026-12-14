import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { PublicSessionContext } from '../auth/public-session-context'
import { PracticeCard, type PracticeItem, type ReplyItem } from './PracticeEditor'
import { CommentCard } from './PracticePage'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

const item: PracticeItem = {
  id: '12345678-1234-1234-1234-123456789abc',
  body: { root: { type: 'root', version: 1, children: [{ type: 'paragraph', children: [{ type: 'text', text: 'A useful practice.' }] }] } },
  published_at: '2026-12-07T10:00:00Z', permalink: '/#/practices/12345678-1234-1234-1234-123456789abc',
  author: { id: 'profile-1', display_name: 'Ada' }, like_count: 2, liked_by_me: false, use_count: 3, used_by_me: true, reply_count: 2,
}

describe('Practice reactions', () => {
  it('shows separate Like and I use it reader states', () => {
    render(<PublicSessionContext.Provider value={{ session: { signedIn: false, loginAvailable: true }, loading: false, refresh: async () => {} }}><MemoryRouter><PracticeCard item={item} /></MemoryRouter></PublicSessionContext.Provider>)
    expect(screen.getByRole('button', { name: 'Like · 2' }).getAttribute('aria-pressed')).toBe('false')
    expect(screen.getByRole('button', { name: 'Use it · 3' }).getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByRole('button', { name: 'Like · 2' }).querySelector('[aria-hidden="true"]')?.textContent).toBe('♥')
    expect(screen.getByRole('button', { name: 'Use it · 3' }).querySelector('[aria-hidden="true"]')?.textContent).toBe('＋')
    expect(screen.getAllByRole('link', { name: 'Comment · 2' }).length).toBeGreaterThan(0)
    expect(screen.getAllByRole('link', { name: 'Reply' }).length).toBeGreaterThan(0)
    expect(screen.getByRole('link', { name: 'Sign in to react' })).toBeTruthy()
    const paper = document.querySelector('.post-paper')
    expect(paper?.getAttribute('data-paper')).toBe('6')
    expect(paper?.textContent).toContain('A useful practice.')
  })

  it('keeps a practice paper color stable when its card renders again', () => {
    const { rerender } = render(<PublicSessionContext.Provider value={{ session: { signedIn: false, loginAvailable: true }, loading: false, refresh: async () => {} }}><MemoryRouter><PracticeCard item={item} /></MemoryRouter></PublicSessionContext.Provider>)
    const paper = document.querySelector('.post-paper')
    expect(paper?.getAttribute('data-paper')).toBe('6')
    rerender(<PublicSessionContext.Provider value={{ session: { signedIn: false, loginAvailable: true }, loading: false, refresh: async () => {} }}><MemoryRouter><PracticeCard item={{ ...item }} /></MemoryRouter></PublicSessionContext.Provider>)
    expect(document.querySelector('.post-paper')?.getAttribute('data-paper')).toBe('6')
  })

  it('persists toggles and replaces count and reader state from the API', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ active: true, count: 3 }), { status: 200 }))
    render(<PublicSessionContext.Provider value={{ session: { signedIn: true, loginAvailable: true }, loading: false, refresh: async () => {} }}><MemoryRouter><PracticeCard item={item} /></MemoryRouter></PublicSessionContext.Provider>)
    fireEvent.click(screen.getByRole('button', { name: 'Like · 2' }))
    expect(await screen.findByRole('button', { name: 'Like · 3' })).toBeTruthy()
    expect(fetchMock).toHaveBeenCalledWith(`/api/practices/${item.id}/like`, expect.objectContaining({ method: 'POST', credentials: 'same-origin' }))
  })

  it('lets the question owner accept a comment and links back to an accepted answer', async () => {
    const question = { ...item, kind: 'question' as const }
    const comment: ReplyItem = { id: 'comment-1', practice_id: question.id, body: item.body, published_at: item.published_at, permalink: '', reply_to_id: null, author: { id: 'profile-2', display_name: 'Grace' } }
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ accepted_answer: { kind: 'comment', id: comment.id } }), { status: 200 }))
    const onAcceptedChange = vi.fn()
    const session = { signedIn: true, loginAvailable: true, profileId: 'profile-1', ownedProfileIds: ['profile-1'] }
    const { rerender } = render(<PublicSessionContext.Provider value={{ session, loading: false, refresh: async () => {} }}><MemoryRouter><CommentCard comment={comment} articleId={question.id} question={question} onAcceptedChange={onAcceptedChange} /></MemoryRouter></PublicSessionContext.Provider>)
    fireEvent.click(screen.getByRole('button', { name: 'Accept answer' }))
    await vi.waitFor(() => expect(onAcceptedChange).toHaveBeenCalledWith({ kind: 'comment', id: comment.id }))
    expect(fetchMock).toHaveBeenCalledWith(`/api/practices/${question.id}/accepted-answer`, expect.objectContaining({ method: 'POST', body: JSON.stringify({ kind: 'comment', id: comment.id }) }))
    rerender(<PublicSessionContext.Provider value={{ session, loading: false, refresh: async () => {} }}><MemoryRouter><CommentCard comment={comment} articleId={question.id} question={{ ...question, accepted_answer: { kind: 'comment', id: comment.id } }} accepted onAcceptedChange={onAcceptedChange} /></MemoryRouter></PublicSessionContext.Provider>)
    expect(screen.getByRole('button', { name: 'Clear accepted answer' })).toBeTruthy()
    rerender(<PublicSessionContext.Provider value={{ session, loading: false, refresh: async () => {} }}><MemoryRouter><PracticeCard item={{ ...question, accepted_answer: { kind: 'comment', id: comment.id } }} /></MemoryRouter></PublicSessionContext.Provider>)
    expect(screen.getByRole('link', { name: 'Jump to accepted answer' }).getAttribute('href')).toBe(`/practices/${question.id}?comment=${comment.id}`)
  })
})
