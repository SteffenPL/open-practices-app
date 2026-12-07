import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import App from '../App'

afterEach(() => { cleanup(); window.location.hash = ''; vi.restoreAllMocks() })

describe('public URL search', () => {
  it('searches by destination and links to a reply and a listing folder', async () => {
    const practiceId = 'practice-123'
    const replyId = 'reply-456'
    vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
      const url = String(input)
      if (url === '/auth/session') return new Response(JSON.stringify({ signedIn: false }), { status: 200 })
      if (url.startsWith('/api/search?')) return new Response(JSON.stringify({
        practices: [{ id: practiceId, body: { root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text: 'A useful practice' }] }] } }, published_at: '2026-12-01T00:00:00Z', permalink: `/#/practices/${practiceId}`, author: { id: 'profile-1', display_name: 'Ada' } }],
        replies: [{ id: replyId, practice_id: practiceId, body: { root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text: 'A useful reply' }] }] } }, published_at: '2026-12-02T00:00:00Z', permalink: `/#/practices/${practiceId}?reply=${replyId}`, reply_to_id: null, author: { id: 'profile-2', display_name: 'Grace' } }],
        listings: [{ id: 'listing-1', profileId: 'profile-3', profileName: 'Lin', category: 'skill', name: 'Tool folder', sourceUrl: 'https://github.com/owner/repo/tree/main/tools/alpha', githubFolder: 'tools/alpha' }],
      }), { status: 200 })
      return new Response('{}', { status: 404 })
    })
    window.location.hash = '#/search'
    render(<App />)

    fireEvent.change(await screen.findByLabelText('Tool, repository, or folder URL'), { target: { value: 'https://github.com/owner/repo/tree/main/tools/alpha' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))

    expect((await screen.findByRole('link', { name: 'Open this reply' })).getAttribute('href')).toBe(`#/practices/${practiceId}?reply=${replyId}`)
    expect(screen.getByRole('heading', { name: 'Practices' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Replies' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Skills and Bundles' })).toBeTruthy()
    expect(screen.getByRole('link', { name: /Open tools\/alpha on GitHub/ }).getAttribute('href')).toBe('https://github.com/owner/repo/tree/main/tools/alpha')
  })
})
