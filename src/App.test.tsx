import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import App from './App'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('public session navigation', () => {
  it('keeps the OAuth sign in entry point for signed-out visitors', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => new Response(JSON.stringify(String(input) === '/auth/session' ? { signedIn: false } : { items: [], has_more: false }), { status: 200 }))
    render(<App />)

    const signIn = (await screen.findAllByRole('link', { name: 'Sign in' }))[0]
    expect(signIn.getAttribute('href')).toBe('/auth/google/start')
    fireEvent.click(screen.getByRole('link', { name: 'Feed' }))
    expect(fetchMock.mock.calls.map(call => call[0])).toContain('/api/feed')
  })

  it('shows the account menu and POST sign-out form for a signed-in visitor', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => new Response(JSON.stringify(String(input) === '/auth/session' ? { signedIn: true, displayName: 'Ada' } : { items: [], has_more: false }), { status: 200 }))
    render(<App />)

    const account = await screen.findByText('Ada')
    expect(account).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'Sign in' })).toBeNull()
    fireEvent.click(account.closest('summary')!)
    const signOut = screen.getByRole('button', { name: 'Sign out' })
    expect(signOut.closest('form')?.getAttribute('action')).toBe('/auth/logout')
    expect(signOut.closest('form')?.getAttribute('method')).toBe('post')
    expect(screen.queryByLabelText('Display name')).toBeNull()
    expect(fetchMock.mock.calls.map(call => call[0]).sort()).toEqual(['/api/feed', '/api/profile/inbox-status', '/auth/session'])
  })

  it('keeps an about subject in the shared header sign-in link', async () => {
    const id = '33333333-3333-4333-8333-333333333333'
    window.location.hash = `/?about=${id}`
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url === '/auth/session') return new Response(JSON.stringify({ signedIn: false }), { status: 200 })
      if (url === `/api/artifacts/${id}`) return new Response(JSON.stringify({ item: { id, title: 'Review', permalink: `/artifacts/${id}`, removed: false } }), { status: 200 })
      return new Response(JSON.stringify({ items: [], has_more: false }), { status: 200 })
    })
    render(<App />)
    const signIn = await screen.findByRole('link', { name: 'Sign in' })
    expect(signIn.getAttribute('href')).toBe(`/auth/google/start?about=${id}`)
  })
})
