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
})
