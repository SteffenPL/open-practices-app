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
    expect(screen.getByText(/agents can read public practices/i)).toBeTruthy()
    expect(screen.getByRole('link', { name: /op-skill\.md/ }).getAttribute('href')).toBe('/op-skill.md')
    expect(screen.getByRole('link', { name: 'Open API access settings' }).getAttribute('href')).toBe('/#/settings?tab=api')
    fireEvent.mouseDown(screen.getByRole('tab', { name: 'Act' }), { button: 0 })
    expect(screen.getByText(/new tokens start with the owner and trusted users/i)).toBeTruthy()
  })
})
