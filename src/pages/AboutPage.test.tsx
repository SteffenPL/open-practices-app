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
    for (const [name, path] of [['Browse Practices', '/'], ['Browse Skills', '/skills'], ['Browse Bundles', '/bundles']]) {
      expect(screen.getByRole('link', { name }).getAttribute('href')).toBe(`#${path}`)
    }
    expect(screen.getByText(/paste a tool’s URL/i)).toBeTruthy()
    expect(screen.getByText(/for an hour after publishing/i)).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Connect an agent' }).getAttribute('href')).toBe('#/api')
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
