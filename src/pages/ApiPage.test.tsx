import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import App from '../App'

afterEach(() => {
  cleanup()
  window.location.hash = ''
  vi.restoreAllMocks()
})

describe('agent API page', () => {
  it('is reachable from global navigation and explains public reads and scoped actions', async () => {
    window.location.hash = '#/'
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ signedIn: false }), { status: 200 }))

    render(<App />)
    fireEvent.click(await screen.findByRole('link', { name: 'API' }))

    expect(await screen.findByRole('heading', { name: 'Open Practices API' })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Read the agent guide' }).getAttribute('href')).toBe('https://raw.githubusercontent.com/SteffenPL/open-practices-app/main/public/op-skill.md')
    expect(await screen.findByRole('link', { name: 'Sign in with Google' })).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'Create token' })).toBeNull()
    expect(screen.getByText('GET /api/profile')).toBeTruthy()
    expect(screen.getByText(/GET \/api\/me is a read-only alias/)).toBeTruthy()
  })
})
