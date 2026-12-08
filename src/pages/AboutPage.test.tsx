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

    expect(await screen.findByRole('heading', { name: 'Tools have a README. Good practice has a story.' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Learn from a person’s experience' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Discuss it, then make it your own' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Follow the links to the source' })).toBeTruthy()
  })

  it('can be reached from the home page through site navigation', async () => {
    window.location.hash = '#/'
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ signedIn: false }), { status: 200 }))

    render(<App />)

    fireEvent.click(await screen.findByRole('link', { name: 'Why share' }))

    expect(await screen.findByRole('heading', { name: 'Tools have a README. Good practice has a story.' })).toBeTruthy()
    expect(window.location.hash).toBe('#/about')
  })
})
