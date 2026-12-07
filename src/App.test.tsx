import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import App from './App'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('public session navigation', () => {
  it('keeps the OAuth sign in entry point for signed-out visitors', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ signedIn: false }), { status: 200 }))
    render(<App />)

    const signIn = await screen.findByRole('link', { name: 'Sign in' })
    expect(signIn.getAttribute('href')).toBe('/auth/google/start')
  })

  it('shows the account menu and POST sign-out form for a signed-in visitor', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ signedIn: true, displayName: 'Ada' }), { status: 200 }))
    render(<App />)

    const account = await screen.findByText('Ada')
    expect(account).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'Sign in' })).toBeNull()
    fireEvent.click(account.closest('summary')!)
    const signOut = screen.getByRole('button', { name: 'Sign out' })
    expect(signOut.closest('form')?.getAttribute('action')).toBe('/auth/logout')
    expect(signOut.closest('form')?.getAttribute('method')).toBe('post')
    expect(screen.queryByLabelText('Display name')).toBeNull()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/auth/session')
  })
})
