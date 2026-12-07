import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { TimelineFeed } from './TimelineFeed'

afterEach(cleanup)

describe('empty feed baseline', () => {
  it('renders the retained feed shell without requesting retired feed data', () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('unexpected request'))
    render(<MemoryRouter><TimelineFeed /></MemoryRouter>)

    expect(screen.getByRole('heading', { name: 'Feed' })).toBeTruthy()
    expect(screen.getByRole('region', { name: 'Practices' })).toBeTruthy()
    expect(screen.getByText('No practices shared yet.')).toBeTruthy()
    expect(screen.queryByRole('searchbox')).toBeNull()
    expect(screen.queryByRole('link', { name: /share/i })).toBeNull()
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
