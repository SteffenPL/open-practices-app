import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { BotTokenSettings } from './BotTokenSettings'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

const defaultBot = { id: 'bot-1', name: 'Default bot', pictureUrl: null, isDefault: true }

describe('bot settings', () => {
  it('edits an existing bot and adds another bot on demand', async () => {
    let bots = [defaultBot]
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input)
      if (url === '/api/bots' && init?.method === 'PATCH') {
        bots = [{ ...bots[0], name: JSON.parse(String(init.body)).name }]
        return new Response(JSON.stringify(bots[0]), { status: 200 })
      }
      if (url === '/api/bots' && init?.method === 'POST') {
        const bot = { id: 'bot-2', ...JSON.parse(String(init.body)), isDefault: false }
        bots = [...bots, bot]
        return new Response(JSON.stringify(bot), { status: 201 })
      }
      if (url.startsWith('/api/bots/') && init?.method === 'PATCH') {
        const body = JSON.parse(String(init.body))
        bots = bots.map(bot => bot.id === 'bot-1' ? { ...bot, ...body } : bot)
        return new Response(JSON.stringify(bots[0]), { status: 200 })
      }
      if (url === '/api/bots') return new Response(JSON.stringify({ items: bots }), { status: 200 })
      if (url === '/api/tokens') return new Response(JSON.stringify({ items: [] }), { status: 200 })
      return new Response('{}', { status: 404 })
    })

    render(<BotTokenSettings section="bots" />)
    expect(await screen.findByRole('heading', { name: 'Default bot' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
    const name = await screen.findByLabelText('Bot name') as HTMLInputElement
    fireEvent.change(name, { target: { value: 'Writing helper' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save bot' }))
    expect(await screen.findByRole('heading', { name: 'Writing helper' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Add bot' }))
    fireEvent.change(screen.getByLabelText('Bot name'), { target: { value: 'Build helper' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add bot' }))
    expect(await screen.findByRole('heading', { name: 'Build helper' })).toBeTruthy()
    await waitFor(() => expect(fetchMock.mock.calls.some(([url, init]) => String(url) === '/api/bots' && init?.method === 'POST')).toBe(true))
  })
})

describe('API access settings', () => {
  it('explains bearer access and shows the issued secret once', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input)
      if (url === '/api/bots') return new Response(JSON.stringify({ items: [defaultBot] }), { status: 200 })
      if (url === '/api/tokens' && init?.method === 'POST') {
        return new Response(JSON.stringify({ id: 'token-1', token: 'op_once-secret' }), { status: 201 })
      }
      if (url === '/api/tokens') return new Response(JSON.stringify({ items: [] }), { status: 200 })
      return new Response('{}', { status: 404 })
    })

    render(<BotTokenSettings section="tokens" ownerNames={{ 'profile-1': 'Main profile' }} showOwner />)
    expect(await screen.findByRole('heading', { name: 'API access' })).toBeTruthy()
    expect(screen.getByText('Authorization: Bearer <your-token>')).toBeTruthy()
    expect(screen.getByText(/public practices, skills, and bundles can be read without a token/i)).toBeTruthy()
    fireEvent.click(screen.getByText('API access and permissions'))
    expect(screen.getByText(/Read, write, and admin/i)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Issue token' }))
    const issueForm = screen.getByRole('heading', { name: 'Issue an access token' })
    const setup = screen.getByRole('heading', { name: 'Add Open Practices to your agent' })
    expect(screen.getByRole('heading', { name: 'API access' }).compareDocumentPosition(issueForm) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(issueForm.compareDocumentPosition(setup) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Permission tier'), { target: { value: 'read-write-admin' } })
    fireEvent.change(screen.getByLabelText('User access'), { target: { value: 'all' } })
    fireEvent.change(screen.getByLabelText('Content access'), { target: { value: 'trusted_and_used' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Create token' }))
    const secret = await screen.findByRole('textbox', { name: 'New access token' }) as HTMLInputElement
    expect(secret.value).toBe('op_once-secret')
    const storage = screen.getByText('Save a token on your agent’s machine').closest('details')!
    expect(storage.open).toBe(true)
    const command = storage.querySelector('pre')!.textContent
    expect(command).toContain('XDG_CONFIG_HOME')
    expect(command).not.toContain(secret.value)
    fireEvent.click(screen.getByRole('button', { name: 'Copy setup command' }))
    expect(await screen.findByText('Select and copy the command below.')).toBeTruthy()
    expect(document.activeElement).toBe(secret)
    expect(secret.compareDocumentPosition(setup) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getByText(/cannot be viewed again/i)).toBeTruthy()
    await waitFor(() => expect(fetchMock.mock.calls.some(([url, init]) => String(url) === '/api/tokens' && init?.method === 'POST')).toBe(true))
    const issue = fetchMock.mock.calls.find(([url, init]) => String(url) === '/api/tokens' && init?.method === 'POST')
    expect(JSON.parse(String(issue?.[1]?.body))).toMatchObject({ botId: 'bot-1', tier: 'read-write-admin', userScope: 'all', contentScope: 'trusted_and_used' })
    expect(JSON.parse(String(issue?.[1]?.body))).not.toHaveProperty('expiresAt')
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss' }))
    fireEvent.click(screen.getByRole('button', { name: 'Issue token' }))
    expect((screen.getByLabelText('Permission tier') as HTMLSelectElement).value).toBe('read-only')
    expect((screen.getByLabelText('User access') as HTMLSelectElement).value).toBe('own')
    expect((screen.getByLabelText('Content access') as HTMLSelectElement).value).toBe('all')
  })

  it('shows empty states only after both collections load successfully', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response(JSON.stringify({ items: [] }), { status: 200 }))
    render(<BotTokenSettings section="tokens" />)
    expect(await screen.findByText('No tokens yet.')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Issue token' }).hasAttribute('disabled')).toBe(true)
  })

  it('shows an error and retry when access lists cannot be loaded', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch')
      .mockRejectedValueOnce(new Error('offline'))
      .mockImplementation(async () => new Response(JSON.stringify({ items: [] }), { status: 200 }))
    render(<BotTokenSettings section="tokens" />)
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.queryByText('No tokens yet.')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('No tokens yet.')).toBeTruthy()
    expect(fetchMock).toHaveBeenCalledTimes(5)
  })

  it('labels owners in merged profiles and formats expirations in UTC', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
      if (String(input) === '/api/bots') return new Response(JSON.stringify({ items: [{ ...defaultBot, ownerProfileId: 'profile-1' }] }), { status: 200 })
      if (String(input).startsWith('/api/profile/trusted-users')) return new Response(JSON.stringify({ items: [] }), { status: 200 })
      return new Response(JSON.stringify({ items: [{ id: 'token-1', name: 'Daily helper', botId: 'bot-1', tier: 'read-only', userScope: 'trusted', contentScope: 'trusted_and_used', createdAt: '2026-01-01T00:00:00Z', expiresAt: '2030-01-01T00:00:00Z', revoked: false }] }), { status: 200 })
    })

    render(<BotTokenSettings section="tokens" ownerNames={{ 'profile-1': 'Main profile' }} showOwner />)
    expect(await screen.findByText(/Default bot · Owned by Main profile/)).toBeTruthy()
    expect(screen.getByText(/Default bot · Owned by Main profile · Read only/)).toBeTruthy()
    expect(document.querySelector('.bot-token-summary p')?.textContent).toContain('My content + trusted users · Trusted members + Use it')
    expect(screen.getByText('Expires Jan 1, 2030 UTC')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Issue token' }))
    expect(screen.getByLabelText(/Expiry date \(UTC\)/)).toBeTruthy()
  })

  it('keeps bot owners distinct before and after linked profile names load', async () => {
    const bots = [
      { ...defaultBot, ownerProfileId: 'owner-1' },
      { id: 'bot-2', name: 'Default bot', pictureUrl: null, isDefault: true, ownerProfileId: 'owner-2' },
    ]
    vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
      const url = String(input)
      if (url === '/api/bots') return new Response(JSON.stringify({ items: bots }), { status: 200 })
      if (url.startsWith('/api/profile/trusted-users')) return new Response(JSON.stringify({ items: [] }), { status: 200 })
      return new Response(JSON.stringify({ items: [] }), { status: 200 })
    })
    const { rerender } = render(<BotTokenSettings section="tokens" ownerProfileId="owner-1" />)
    fireEvent.click(await screen.findByRole('button', { name: 'Issue token' }))
    let botOptions = (screen.getByLabelText('Bot') as HTMLSelectElement).options
    expect(botOptions[0].textContent).toContain('owner-1')
    expect(botOptions[1].textContent).toContain('owner-2')

    rerender(<BotTokenSettings section="tokens" ownerProfileId="owner-1" ownerNames={{ 'owner-1': 'Joi', 'owner-2': 'Joi' }} showOwner />)
    botOptions = (screen.getByLabelText('Bot') as HTMLSelectElement).options
    expect(botOptions[0].textContent).toBe('Default bot (default) · Joi (owner-1)')
    expect(botOptions[1].textContent).toBe('Default bot (default) · Joi (owner-2)')
  })

  it('keeps a successfully revoked token from appearing active when refresh fails and offers retry', async () => {
    let tokenGets = 0
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input)
      if (url === '/api/bots') return new Response(JSON.stringify({ items: [defaultBot] }), { status: 200 })
      if (url === '/api/profile/trusted-users') return new Response(JSON.stringify({ items: [] }), { status: 200 })
      if (url === '/api/tokens' && init?.method === 'DELETE') return new Response('{}', { status: 200 })
      if (url === '/api/tokens' && init?.method === undefined) {
        tokenGets += 1
        if (tokenGets === 2) return new Response('{}', { status: 503 })
        return new Response(JSON.stringify({ items: [{ id: 'token-1', name: 'Daily helper', botId: 'bot-1', tier: 'read-only', createdAt: '2026-01-01T00:00:00Z', expiresAt: '2030-01-01T00:00:00Z', revoked: false }] }), { status: 200 })
      }
      if (url === '/api/tokens/token-1' && init?.method === 'DELETE') return new Response('{}', { status: 200 })
      return new Response('{}', { status: 404 })
    })

    render(<BotTokenSettings section="tokens" />)
    await screen.findByRole('button', { name: 'Revoke' })
    fireEvent.click(screen.getByRole('button', { name: 'Revoke' }))
    expect(await screen.findByText('Revoked')).toBeTruthy()
    expect(await screen.findByText('Token revoked, but the list could not refresh. Retry to update it.')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Retry' })).toBeTruthy()
    expect(fetchMock).toHaveBeenCalledWith('/api/tokens/token-1', expect.objectContaining({ method: 'DELETE' }))
  })

  it('updates an active status after its expiry while the panel remains open', async () => {
    const now = Date.now()
    vi.useFakeTimers({ now, toFake: ['setTimeout', 'clearTimeout', 'Date'] })
    const expiry = new Date(now + 10_000).toISOString()
    vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
      if (String(input) === '/api/bots') return new Response(JSON.stringify({ items: [defaultBot] }), { status: 200 })
      return new Response(JSON.stringify({ items: [{ id: 'token-1', name: 'Short token', botId: 'bot-1', tier: 'read-only', createdAt: new Date(now - 60_000).toISOString(), expiresAt: expiry, revoked: false }] }), { status: 200 })
    })

    render(<BotTokenSettings section="tokens" />)
    await act(async () => { await Promise.resolve(); await Promise.resolve(); await Promise.resolve(); await Promise.resolve() })
    expect(screen.getByText('Active')).toBeTruthy()
    act(() => { vi.advanceTimersByTime(10_001) })
    expect(screen.getByText('Expired')).toBeTruthy()
    vi.useRealTimers()
  })

  it('searches for trusted members and saves private trust choices', async () => {
    const requests: Array<{ url: string; init?: RequestInit }> = []
    let finishTrustRequest: (() => void) | undefined
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input)
      requests.push({ url, init })
      if (url === '/api/bots') return new Response(JSON.stringify({ items: [defaultBot] }), { status: 200 })
      if (url.startsWith('/api/profile/trusted-users/joi-profile')) {
        if (init?.method === 'POST') return new Promise(resolve => { finishTrustRequest = () => resolve(new Response('{}', { status: 200 })) })
        return new Response('{}', { status: 200 })
      }
      if (url.startsWith('/api/profile/trusted-users')) return new Response(JSON.stringify({ items: [] }), { status: 200 })
      if (url === '/api/profiles/search?q=joi') return new Response(JSON.stringify({ items: [{ id: 'joi-profile', display_name: 'Joi' }] }), { status: 200 })
      return new Response(JSON.stringify({ items: [] }), { status: 200 })
    })

    render(<BotTokenSettings section="tokens" ownerProfileId="owner-1" ownerNames={{ 'owner-1': 'Main profile', 'owner-2': 'Second profile' }} showOwner />)
    fireEvent.click(await screen.findByText(/People this profile trusts/))
    fireEvent.change(screen.getByLabelText('Find a person to trust'), { target: { value: 'joi' } })
    const searchLink = await screen.findByRole('link', { name: 'Joi' })
    expect(searchLink.getAttribute('href')).toBe('/profile/joi-profile')
    fireEvent.click(screen.getByRole('button', { name: 'Trust' }))
    expect(screen.getByLabelText('Profile to manage trust for').hasAttribute('disabled')).toBe(true)
    finishTrustRequest?.()
    expect(await screen.findByText('Joi')).toBeTruthy()
    const saved = requests.find(request => request.url === '/api/profile/trusted-users/joi-profile?ownerProfileId=owner-1' && request.init?.method === 'POST')
    expect(saved).toBeTruthy()
    expect(saved?.init?.headers).toMatchObject({ 'X-Open-Practices': '1' })
    expect(screen.getByRole('link', { name: 'Joi' }).getAttribute('href')).toBe('/profile/joi-profile')
    fireEvent.click(screen.getByRole('button', { name: 'Remove' }))
    await waitFor(() => expect(requests.some(request => request.url === '/api/profile/trusted-users/joi-profile?ownerProfileId=owner-1' && request.init?.method === 'DELETE')).toBe(true))
  })
})
