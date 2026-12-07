import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import App from '../App'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

describe('profile identity', () => {
  it('shows the public identity associated with the profile URL', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url === '/auth/session') return new Response(JSON.stringify({ signedIn: false }), { status: 200 })
      if (url === '/api/profile/profile-123') return new Response(JSON.stringify({ id: 'profile-123', displayName: 'Ada Lovelace', githubHandle: 'ada-dev', pictureUrl: 'https://images.example/ada.png' }), { status: 200 })
      if (url.includes('/listings?category=skill')) return new Response(JSON.stringify({ items: [], examples: { skill: [{ name: 'Example skill one', url: 'https://github.com/one/skill' }, { name: 'Example skill two', url: 'https://github.com/two/skill' }], bundle: [{ name: 'Example bundle one', url: 'https://github.com/one/bundle' }, { name: 'Example bundle two', url: 'https://github.com/two/bundle' }] } }), { status: 200 })
      if (url.includes('/listings?category=bundle')) return new Response(JSON.stringify({ items: [], examples: { skill: [{ name: 'Example skill one', url: 'https://github.com/one/skill' }, { name: 'Example skill two', url: 'https://github.com/two/skill' }], bundle: [{ name: 'Example bundle one', url: 'https://github.com/one/bundle' }, { name: 'Example bundle two', url: 'https://github.com/two/bundle' }] } }), { status: 200 })
      return new Response('{}', { status: 404 })
    })
    window.location.hash = '#/profile/profile-123'
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Ada Lovelace' })).toBeTruthy()
    expect(screen.getByText('@ada-dev')).toBeTruthy()
    expect(screen.getByRole('img', { name: 'Ada Lovelace' }).getAttribute('src')).toBe('https://images.example/ada.png')
    expect(screen.getAllByRole('tab').map(tab => tab.textContent)).toEqual(['Feed', 'Practices', 'Skills', 'Bundles', 'Used Practices'])
    fireEvent.click(screen.getByRole('tab', { name: 'Skills' }))
    expect(await screen.findByText('Example skill one')).toBeTruthy()
    expect(screen.getByText('Example skill two')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Bundles' }))
    expect(await screen.findByText('Example bundle one')).toBeTruthy()
    expect(screen.getByText('Example bundle two')).toBeTruthy()
  })

  it('starts a Practice with the GitHub source retained as a Lexical link', async () => {
    const sourceUrl = 'https://github.com/owner/repo/tree/main/skills'
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url === '/auth/session') return new Response(JSON.stringify({ signedIn: true, profileId: 'profile-123' }), { status: 200 })
      if (url === '/api/profile/profile-123') return new Response(JSON.stringify({ id: 'profile-123', displayName: 'Ada', githubHandle: null, pictureUrl: null }), { status: 200 })
      if (url.includes('/listings?category=skill')) return new Response(JSON.stringify({ items: [{ id: 'listing-1', profileId: 'profile-123', category: 'skill', name: 'Repo skill', sourceUrl, githubOwner: 'owner', githubRepo: 'repo', githubFolder: 'skills' }], examples: { skill: [], bundle: [] } }), { status: 200 })
      if (url === '/api/practices') return new Response(JSON.stringify({ items: [], has_more: false }), { status: 200 })
      return new Response('{}', { status: 404 })
    })
    window.location.hash = '#/profile/profile-123'
    render(<App />)
    fireEvent.click(await screen.findByRole('tab', { name: 'Skills' }))
    fireEvent.click(await screen.findByRole('link', { name: 'Write a Practice using this' }))
    const editorLink = await screen.findByRole('link', { name: sourceUrl })
    expect(editorLink.getAttribute('href')).toBe(sourceUrl)
  })

  it('labels published, used, and listed activity distinctly in chronological profile Feed', async () => {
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
    expect(await screen.findByText('Published a Practice')).toBeTruthy()
    expect(screen.getByText('Listed a Skill')).toBeTruthy()
    expect(screen.getByText('Started using a Practice')).toBeTruthy()
    const labels = screen.getAllByText(/(?:Published|Replied|Listed|Started)/).map(element => element.textContent)
    expect(labels.map(label => label?.startsWith('Published a Practice') ? 'Published a Practice' : label?.startsWith('Replied to a Practice') ? 'Replied to a Practice' : label?.startsWith('Listed a Skill') ? 'Listed a Skill' : label?.startsWith('Started using a Practice') ? 'Started using a Practice' : 'unknown')).toEqual(['Published a Practice', 'Listed a Skill', 'Started using a Practice'])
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
    expect(await screen.findByRole('heading', { name: 'Profile settings' })).toBeTruthy()
    expect(await screen.findByLabelText('Display name')).toBeTruthy()
    expect(screen.getByLabelText('Profile picture URL')).toBeTruthy()
    expect(screen.getByLabelText('GitHub handle')).toBeTruthy()
    expect(screen.getByText(/not verified/i)).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Verify with GitHub' }).getAttribute('href')).toBe('/auth/github/claim/start')
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PATCH')).toBe(false)
    fireEvent.change(screen.getByLabelText('Display name'), { target: { value: 'Ada Lovelace' } })
    fireEvent.change(screen.getByLabelText('Profile picture URL'), { target: { value: 'https://images.example/ada.png' } })
    fireEvent.change(screen.getByLabelText('GitHub handle'), { target: { value: 'ada-dev' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))
    await waitFor(() => expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PATCH')).toBe(true))
    const save = fetchMock.mock.calls.find(([, init]) => init?.method === 'PATCH')
    expect(JSON.parse(String(save?.[1]?.body))).toEqual({ displayName: 'Ada Lovelace', pictureUrl: 'https://images.example/ada.png', githubHandle: 'ada-dev' })
    expect(await screen.findByText('Profile updated.')).toBeTruthy()
  })
})
