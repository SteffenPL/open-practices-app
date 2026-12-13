import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { TimelineFeed } from './TimelineFeed'
import { PublicSessionContext } from '../auth/public-session-context'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

describe('Practice feed', () => {
  it('loads the public feed while signed out and shows a public Practice', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ items: [{
      id: '12345678-1234-1234-1234-123456789abc',
      body: { root: { type: 'root', version: 1, children: [{ type: 'paragraph', children: [{ type: 'text', text: 'A sentence that helps.' }] }] } },
      published_at: '2026-12-07T10:00:00Z', permalink: '/#/practices/12345678-1234-1234-1234-123456789abc',
      author: { id: 'profile-1', display_name: 'Ada' },
    }], has_more: false }), { status: 200 }))
    render(<PublicSessionContext.Provider value={{ session: { signedIn: false, loginAvailable: true }, loading: false, refresh: async () => {} }}><MemoryRouter><TimelineFeed /></MemoryRouter></PublicSessionContext.Provider>)

    expect(await screen.findByText('A sentence that helps.')).toBeTruthy()
    expect(screen.getByText('Ada')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Open Practice' }).getAttribute('href')).toBe('/practices/12345678-1234-1234-1234-123456789abc')
    expect(screen.getByRole('link', { name: 'Sign in to react' }).getAttribute('href')).toBe('/auth/google/start')
  })

  it('shows an empty state after a successful empty feed response', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ items: [], has_more: false }), { status: 200 }))
    render(<PublicSessionContext.Provider value={{ session: { signedIn: false, loginAvailable: true }, loading: false, refresh: async () => {} }}><MemoryRouter><TimelineFeed /></MemoryRouter></PublicSessionContext.Provider>)
    expect(await screen.findByText('Nothing shared yet.')).toBeTruthy()
    expect(screen.getByRole('region', { name: 'Feed' })).toBeTruthy()
    expect(fetchMock).toHaveBeenCalledWith('/api/feed', { headers: { Accept: 'application/json' } })
  })

  it('publishes from the question composer as a Question', async () => {
    const posted: RequestInit[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const path = String(input)
      if (path === '/api/practices?kind=question') return new Response(JSON.stringify({ items: [], has_more: false }), { status: 200 })
      if (path === '/api/practices' && init?.method === 'POST') {
        posted.push(init)
        const body = JSON.parse(String(init.body))
        return new Response(JSON.stringify({ item: {
          id: 'question-1', kind: body.kind, body: body.body, published_at: new Date().toISOString(), permalink: '/#/practices/question-1',
          author: { id: 'profile-1', display_name: 'Ada' }, reply_count: 0,
        } }), { status: 201 })
      }
      return new Response(JSON.stringify({ items: [], has_more: false }), { status: 200 })
    })
    render(<PublicSessionContext.Provider value={{ session: { signedIn: true, loginAvailable: true, profileId: 'profile-1' }, loading: false, refresh: async () => {} }}><MemoryRouter initialEntries={['/feed?compose=question']}><TimelineFeed /></MemoryRouter></PublicSessionContext.Provider>)
    const editor = await screen.findByRole('textbox', { name: 'Question text' })
    editor.textContent = 'How do you organize research notes?'
    fireEvent.input(editor, { inputType: 'insertText', data: 'How do you organize research notes?' })
    fireEvent.click(screen.getByRole('button', { name: 'Publish question' }))
    expect(await screen.findByText('Question')).toBeTruthy()
    expect(posted).toHaveLength(1)
    const published = JSON.parse(String(posted[0].body))
    expect(published.kind).toBe('question')
    expect(published.body.root).toBeTruthy()
  })

  it('shows owner controls and removes a deleted Practice from the feed', async () => {
    const id = '12345678-1234-1234-1234-123456789abc'
    const fetchMock = vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(new Response(JSON.stringify({ items: [{
        id, body: { root: { type: 'root', version: 1, children: [{ type: 'paragraph', children: [{ type: 'text', text: 'My practice.' }] }] } },
        published_at: new Date(0).toISOString(), edit_until: new Date(3600000).toISOString(), permalink: `/#/practices/${id}`, author: { id: 'profile-1', display_name: 'Ada' },
      }], has_more: false }), { status: 200 }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    render(<PublicSessionContext.Provider value={{ session: { signedIn: true, loginAvailable: true, profileId: 'profile-1' }, loading: false, refresh: async () => {} }}><MemoryRouter><TimelineFeed /></MemoryRouter></PublicSessionContext.Provider>)
    expect(await screen.findByText('My practice.')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Edit' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    expect(await screen.findByText('Nothing shared yet.')).toBeTruthy()
    expect(fetchMock).toHaveBeenLastCalledWith(`/api/practices/${id}`, { method: 'DELETE', credentials: 'same-origin' })
  })
})
