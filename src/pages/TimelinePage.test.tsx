import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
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
    expect(screen.getByRole('link', { name: 'Sign in' }).getAttribute('href')).toBe('/auth/google/start')
  })

  it('shows an empty state after a successful empty feed response', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ items: [], has_more: false }), { status: 200 }))
    render(<PublicSessionContext.Provider value={{ session: { signedIn: false, loginAvailable: true }, loading: false, refresh: async () => {} }}><MemoryRouter><TimelineFeed /></MemoryRouter></PublicSessionContext.Provider>)
    expect(await screen.findByText('No practices shared yet.')).toBeTruthy()
    expect(screen.getByRole('region', { name: 'Practices' })).toBeTruthy()
    expect(fetchMock).toHaveBeenCalledWith('/api/practices', { headers: { Accept: 'application/json' } })
  })
})
