import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import App from '../App'

afterEach(() => {
  cleanup()
  window.location.hash = ''
  vi.restoreAllMocks()
})

describe('public About page', () => {
  it('opens directly at the public hash route', async () => {
    window.location.hash = '#/about'
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ signedIn: false }), { status: 200 }))

    render(<App />)

    expect(await screen.findByRole('heading', { name: 'Welcome to Open Practices' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'What you can share' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Practice What you tried' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Skill How to do it again' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Bundle Your working setup' })).toBeTruthy()
    expect(screen.getByRole('group', { name: 'In a session' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Use a Skill in a session' })).toBeTruthy()
    expect(screen.getByText(/share a spark/i)).toBeTruthy()
    expect(screen.getByText(/meeting follow-up/i)).toBeTruthy()
    expect(screen.getByText(/newsletter Bundle/i)).toBeTruthy()
    expect(screen.getAllByText(/writing-humor/i)).toHaveLength(2)
    expect(screen.getByText(/available at/i)).toBeTruthy()
    expect(screen.getAllByRole('link', { name: 'Profile settings' })).toHaveLength(2)
  })

  it('can be reached from the home page through site navigation', async () => {
    window.location.hash = '#/'
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ signedIn: false }), { status: 200 }))

    render(<App />)

    fireEvent.click(await screen.findByRole('link', { name: 'Welcome' }))

    expect(await screen.findByRole('heading', { name: 'Welcome to Open Practices' })).toBeTruthy()
    expect(window.location.hash).toBe('#/about')
  })
})
