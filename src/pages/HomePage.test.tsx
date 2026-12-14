import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import App from '../App'

afterEach(() => {
  cleanup()
  window.location.hash = ''
  vi.restoreAllMocks()
})

describe('merged home page', () => {
  it('keeps the welcome guidance and agent connection on Home', async () => {
    window.location.hash = '#/'
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ signedIn: false }), { status: 200 }))
    render(<App />)

    expect(await screen.findByText(/Share reusable agent instructions as a Skill/i)).toBeTruthy()
    expect(screen.getByText('Using an agent?')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'connect an agent' }).getAttribute('href')).toBe('#/api')
  })

  it('sends the former Welcome route to Home', async () => {
    window.location.hash = '#/about'
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ signedIn: false }), { status: 200 }))
    render(<App />)

    expect(await screen.findByRole('heading', { name: 'What would you like to do better?' })).toBeTruthy()
    expect(window.location.hash).toBe('#/')
  })

  it('redirects legacy collection links into the matching Feed filter and keeps creation state', async () => {
    window.location.hash = '#/bundles?new=1'
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ items: [] }), { status: 200 }))
    render(<App />)

    expect(await screen.findByRole('heading', { name: 'Feed' })).toBeTruthy()
    expect(window.location.hash).toBe('#/feed?type=bundle&new=1')
    expect(screen.getByRole('navigation', { name: 'Filter feed by type' }).querySelector('[aria-current="page"]')?.textContent).toBe('Bundles')
  })
})
