import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import App from '../App'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

describe('profile identity', () => {
  it('shows the public identity associated with the profile URL', async () => {
    vi.spyOn(HTMLImageElement.prototype, 'complete', 'get').mockReturnValue(true)
    vi.spyOn(HTMLImageElement.prototype, 'naturalWidth', 'get').mockReturnValue(64)
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url === '/auth/session') return new Response(JSON.stringify({ signedIn: false }), { status: 200 })
      if (url === '/api/profile/profile-123') return new Response(JSON.stringify({ id: 'profile-123', displayName: 'Ada Lovelace', githubHandle: 'ada-dev', pictureUrl: 'https://images.example/ada.png' }), { status: 200 })
      if (url === '/api/profile/profile-123/practices') return new Response(JSON.stringify({ items: [] }), { status: 200 })
      if (url.includes('/artifacts')) return new Response(JSON.stringify({ items: [
        { id: 'skill-1', category: 'skill', name: 'Example skill one', title: 'Example skill one', githubOwner: 'one', githubRepo: 'skill' },
        { id: 'bundle-1', category: 'bundle', name: 'Example bundle one', title: 'Example bundle one', githubOwner: 'one', githubRepo: 'bundle' },
      ], examples: { skill: [], bundle: [] } }), { status: 200 })
      return new Response('{}', { status: 404 })
    })
    window.location.hash = '#/profile/profile-123'
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Ada Lovelace' })).toBeTruthy()
    expect(screen.getByRole('link', { name: '@ada-dev' }).getAttribute('href')).toBe('https://github.com/ada-dev')
    expect(screen.getByRole('img', { name: 'Ada Lovelace' }).getAttribute('src')).toBe('https://images.example/ada.png')
    expect(screen.getAllByRole('tab').map(tab => tab.textContent)).toEqual(['Feed', 'Practices', 'Skills', 'Bundles', 'Used Practices'])
    fireEvent.click(screen.getByRole('tab', { name: 'Practices' }))
    expect(await screen.findByText('No Practices published yet.')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Skills' }))
    expect(await screen.findByText('Example skill one')).toBeTruthy()
    expect(screen.queryByText('Example bundle one')).toBeNull()
    fireEvent.click(screen.getByRole('tab', { name: 'Bundles' }))
    expect(await screen.findByText('Example bundle one')).toBeTruthy()
    expect(screen.queryByText('Example skill one')).toBeNull()
  })

  it('shows profile artifacts in their separate category collections', async () => {
    const sourceUrl = 'https://github.com/owner/repo/tree/main/skills'
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url === '/auth/session') return new Response(JSON.stringify({ signedIn: true, profileId: 'profile-123' }), { status: 200 })
      if (url === '/api/profile/profile-123') return new Response(JSON.stringify({ id: 'profile-123', displayName: 'Ada', githubHandle: null, pictureUrl: null }), { status: 200 })
      if (url === '/api/profile/profile-123/practices') return new Response(JSON.stringify({ items: [] }), { status: 200 })
      if (url.includes('/artifacts')) return new Response(JSON.stringify({ items: [{ id: 'listing-1', profileId: 'profile-123', category: 'skill', name: 'Repo skill', title: 'Repo skill', sourceUrl, githubOwner: 'owner', githubRepo: 'repo', githubFolder: 'skills' }], examples: { skill: [], bundle: [] } }), { status: 200 })
      if (url === '/api/practices') return new Response(JSON.stringify({ items: [], has_more: false }), { status: 200 })
      return new Response('{}', { status: 404 })
    })
    window.location.hash = '#/profile/profile-123'
    render(<App />)
    fireEvent.click(await screen.findByRole('tab', { name: 'Skills' }))
    expect(await screen.findByText('Repo skill')).toBeTruthy()
    expect(screen.getByText('Skill', { exact: true })).toBeTruthy()
    expect(screen.getAllByRole('link', { name: 'Reply' }).some(link => link.getAttribute('href') === '#/?about=listing-1')).toBe(true)
  })

  it('shows published, used, and listed entries in chronological profile Feed', async () => {
    const practice = (id: string, authorId = 'profile-123') => ({
      id, body: { root: { type: 'root', version: 1, children: [{ type: 'paragraph', children: [{ type: 'text', text: id }] }] } },
      published_at: '2026-12-01T00:00:00Z', permalink: `/#/practices/${id}`, author: { id: authorId, display_name: 'Ada' },
    })
    vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
      const url = String(input)
      if (url === '/auth/session') return new Response(JSON.stringify({ signedIn: false }), { status: 200 })
      if (url === '/api/profile/profile-123') return new Response(JSON.stringify({ id: 'profile-123', displayName: 'Ada', githubHandle: null, pictureUrl: null }), { status: 200 })
      if (url.endsWith('/activity')) return new Response(JSON.stringify({ items: [
        { type: 'practice', at: '2026-12-04T00:00:00Z', item: practice('practice-1') },
        { type: 'listing', at: '2026-12-02T00:00:00Z', item: { id: 'listing-1', category: 'skill', name: 'Ada skill', sourceUrl: 'https://github.com/ada/skill', githubOwner: 'ada', githubRepo: 'skill', githubFolder: '' } },
        { type: 'use', at: '2026-12-01T00:00:00Z', item: practice('used-1', 'other-profile') },
      ] }), { status: 200 })
      return new Response('{}', { status: 404 })
    })
    window.location.hash = '#/profile/profile-123'
    render(<App />)
    expect(await screen.findByText('practice-1')).toBeTruthy()
    expect(screen.getByText('Ada skill')).toBeTruthy()
    expect(screen.getByText('used-1')).toBeTruthy()
    const entries = [...document.querySelectorAll('.profile-activity > .practice-card')].map(entry => entry.textContent || '')
    expect(entries).toHaveLength(3)
    expect(entries[0]).toContain('practice-1')
    expect(entries[1]).toContain('Ada skill')
    expect(entries[2]).toContain('used-1')
    expect(document.querySelector('.profile-activity-label')).toBeNull()
  })

  it('lets the signed-in owner update their public identity in private settings', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input)
      if (url === '/auth/session') return new Response(JSON.stringify({ signedIn: true, profileId: 'profile-123', displayName: 'Ada' }), { status: 200 })
      if (url === '/api/profile' && init?.method === 'PATCH') return new Response(JSON.stringify({ id: 'profile-123', displayName: 'Ada Lovelace', githubHandle: 'ada-dev', pictureUrl: 'https://images.example/ada.png' }), { status: 200 })
      if (url === '/api/profile') return new Response(JSON.stringify({ id: 'profile-123', displayName: 'Ada', githubHandle: '', pictureUrl: '' }), { status: 200 })
      if (url === '/api/profile/github-claim') return new Response(JSON.stringify({ verifiedLogin: null }), { status: 200 })
      return new Response('{}', { status: 404 })
    })
    window.location.hash = '#/settings'
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Settings' })).toBeTruthy()
    expect(await screen.findByLabelText('Display name')).toBeTruthy()
    expect(screen.getByLabelText('Profile picture URL')).toBeTruthy()
    expect(screen.queryByLabelText('GitHub handle')).toBeNull()
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PATCH')).toBe(false)
    fireEvent.change(screen.getByLabelText('Display name'), { target: { value: 'Ada Lovelace' } })
    fireEvent.change(screen.getByLabelText('Profile picture URL'), { target: { value: 'https://images.example/ada.png' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))
    await waitFor(() => expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PATCH')).toBe(true))
    const save = fetchMock.mock.calls.find(([, init]) => init?.method === 'PATCH')
    expect(JSON.parse(String(save?.[1]?.body))).toEqual({ displayName: 'Ada Lovelace', pictureUrl: 'https://images.example/ada.png' })
    expect(await screen.findByText('Profile updated.')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Accounts' }))
    expect(await screen.findByText(/GitHub is optional\. The shared profile shows its primary profile’s verified login/i)).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Verify with GitHub' }).getAttribute('href')).toBe('/auth/github/claim/start')
  })

  it('routes settings tabs, keeps OAuth return messages in Accounts, and reads the verified GitHub login from the API', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
      const url = String(input)
      if (url === '/auth/session') return new Response(JSON.stringify({ signedIn: true, profileId: 'profile-123', displayName: 'Ada' }), { status: 200 })
      if (url === '/api/profile') return new Response(JSON.stringify({ id: 'profile-123', displayName: 'Ada', githubHandle: '', pictureUrl: '' }), { status: 200 })
      if (url === '/api/profile/github-claim') return new Response(JSON.stringify({ verifiedLogin: 'trusted-login' }), { status: 200 })
      if (url === '/api/profile/groups') return new Response(JSON.stringify({ members: [{ id: 'profile-123', displayName: 'Ada', primary: true }] }), { status: 200 })
      return new Response('{}', { status: 404 })
    })
    window.location.hash = '#/settings?githubClaim=untrusted-login'
    render(<App />)

    expect((await screen.findByRole('tab', { name: 'Accounts' })).getAttribute('aria-selected')).toBe('true')
    await waitFor(() => expect(document.querySelector('.github-verification p')?.textContent).toContain('Connected as @trusted-login.'))
    expect(screen.getByText(/verification completed/i)).toBeTruthy()
    await waitFor(() => expect(window.location.hash).toBe('#/settings?tab=accounts'))

    fireEvent.click(screen.getByRole('tab', { name: 'API access' }))
    await waitFor(() => expect(window.location.hash).toBe('#/settings?tab=api'))
    fireEvent.keyDown(screen.getByRole('tab', { name: 'API access' }), { key: 'ArrowLeft' })
    expect(screen.getByRole('tab', { name: 'Bots' }).getAttribute('aria-selected')).toBe('true')
    await waitFor(() => expect(window.location.hash).toBe('#/settings?tab=bots'))
  })
})
