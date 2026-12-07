import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import App from '../App'

afterEach(() => { cleanup(); window.location.hash = ''; vi.restoreAllMocks() })

describe('bot and token settings', () => {
  it('shows bots, issues a default token, and reveals the secret once', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input)
      if (url === '/auth/session') return new Response(JSON.stringify({ signedIn: true, profileId: 'profile-1' }), { status: 200 })
      if (url === '/api/profile') return new Response(JSON.stringify({ id: 'profile-1', displayName: 'Ada', githubHandle: null, pictureUrl: null }), { status: 200 })
      if (url === '/api/bots' && init?.method === 'POST') return new Response(JSON.stringify({ id: 'bot-2', name: 'Build bot', pictureUrl: null, isDefault: false }), { status: 201 })
      if (url === '/api/bots') return new Response(JSON.stringify({ items: [{ id: 'bot-1', name: 'Default bot', pictureUrl: null, isDefault: true }] }), { status: 200 })
      if (url === '/api/tokens' && init?.method === 'POST') return new Response(JSON.stringify({ id: 'token-1', token: 'op_once-secret' }), { status: 201 })
      if (url === '/api/tokens') return new Response(JSON.stringify({ items: [] }), { status: 200 })
      return new Response('{}', { status: 404 })
    })
    window.location.hash = '#/settings'
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Bots and access tokens' })).toBeTruthy()
    expect(await screen.findByLabelText('Default bot name')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Create token' }))
    expect(await screen.findByText('op_once-secret')).toBeTruthy()
    await waitFor(() => expect(fetchMock.mock.calls.some(([url, init]) => String(url) === '/api/tokens' && init?.method === 'POST')).toBe(true))
    const issue = fetchMock.mock.calls.find(([url, init]) => String(url) === '/api/tokens' && init?.method === 'POST')
    expect(JSON.parse(String(issue?.[1]?.body))).toMatchObject({ botId: 'bot-1', tier: 'read-only' })
    expect(JSON.parse(String(issue?.[1]?.body))).not.toHaveProperty('expiresAt')
    expect(screen.getByText(/cannot be viewed again/i)).toBeTruthy()
  })
})
