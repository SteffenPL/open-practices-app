import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { PublicSessionProvider } from '../auth/PublicSessionProvider'
import { Header } from '../components/Header'
import { PublicToolsPage } from './PublicToolsPage'
import { TimelinePage } from './TimelinePage'
import { NewPracticePage, NewToolPage } from './CreatePages'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function jsonResponse(body: unknown, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => body }
}

describe('public contribution flows', () => {
  it('offers guest actions and a sign-in URL with an allowlisted resume target', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ signedIn: false, loginAvailable: true })))
    render(<PublicSessionProvider><MemoryRouter initialEntries={['/tools/new']}>
      <><Header theme="day" onThemeChange={() => {}} /><NewToolPage /></>
    </MemoryRouter></PublicSessionProvider>)

    const link = await screen.findByRole('link', { name: 'Sign in with Google' })
    expect(link.getAttribute('href')).toBe('/auth/google/start?returnTo=tool')
    expect(screen.getByRole('link', { name: 'Sign in' })).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'New practice' })).toBeNull()
    expect(screen.queryByRole('link', { name: 'New tool' })).toBeNull()
  })

  it.each(['practice', 'tool'] as const)('shows the page-specific creation link for %s', async kind => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ items: [], has_more: false })))
    render(<MemoryRouter>{kind === 'tool'
      ? <PublicToolsPage />
      : <TimelinePage searchQuery="" onSearchChange={() => {}} />}</MemoryRouter>)
    expect(screen.getByRole('link', { name: 'New ' + kind }).getAttribute('href')).toBe(kind === 'tool' ? '/tools/new' : '/new')
    expect(screen.queryByRole('link', { name: kind === 'tool' ? 'New practice' : 'New tool' })).toBeNull()
    await screen.findByText(kind === 'tool' ? 'No matching tools.' : 'No practices have been published yet.')
  })

  it('uses the practice resume target for a guest creating a practice', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ signedIn: false, loginAvailable: true })))
    render(<PublicSessionProvider><MemoryRouter initialEntries={['/new']}><NewPracticePage /></MemoryRouter></PublicSessionProvider>)
    expect((await screen.findByRole('link', { name: 'Sign in with Google' })).getAttribute('href'))
      .toBe('/auth/google/start?returnTo=practice')
  })

  it('posts an authenticated practice and resumes at its public detail page', async () => {
    const fetchMock = vi.fn().mockImplementation((path: string) => path === '/auth/session'
      ? jsonResponse({ signedIn: true, loginAvailable: true, displayName: 'Taylor' })
      : jsonResponse({ id: 'created-practice' }, 201))
    vi.stubGlobal('fetch', fetchMock)
    render(<PublicSessionProvider><MemoryRouter initialEntries={['/new']}><Routes>
      <Route path="/new" element={<NewPracticePage />} />
      <Route path="/practice/:id" element={<p>Created practice</p>} />
    </Routes></MemoryRouter></PublicSessionProvider>)

    fireEvent.change(await screen.findByLabelText('Title'), { target: { value: 'A useful routine' } })
    fireEvent.change(screen.getByLabelText('Practice'), { target: { value: 'First, check the result.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Publish practice' }))

    expect(await screen.findByText('Created practice')).toBeTruthy()
    const request = fetchMock.mock.calls.find(([path]) => path === '/api/practices')
    expect(request?.[1]).toMatchObject({
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Open-Practices': '1' },
      body: JSON.stringify({ title: 'A useful routine', body: 'First, check the result.' }),
    })
  })

  it('posts the tool fields and supports the profile menu with keyboard dismissal', async () => {
    const fetchMock = vi.fn().mockImplementation((path: string) => path === '/auth/session'
      ? jsonResponse({ signedIn: true, loginAvailable: true, displayName: 'Riley' })
      : path === '/api/profile' ? jsonResponse({ displayName: 'Riley Hart' })
        : jsonResponse({ id: 'new-tool' }, 201))
    vi.stubGlobal('fetch', fetchMock)
    render(<PublicSessionProvider><MemoryRouter initialEntries={['/tools/new']}><Routes>
      <Route path="/tools/new" element={<><Header theme="day" onThemeChange={() => {}} /><NewToolPage /></>} />
      <Route path="/tools/:id" element={<p>Created tool</p>} />
    </Routes></MemoryRouter></PublicSessionProvider>)

    const summary = await screen.findByLabelText('Account profile menu, Riley')
    expect(summary).toBeTruthy()
    fireEvent.click(summary!)
    expect(screen.getByLabelText('Display name')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Display name'), { target: { value: 'Riley Hart' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save name' }))
    expect(await screen.findByText('Name saved.')).toBeTruthy()
    expect(await screen.findByLabelText('Account profile menu, Riley Hart')).toBeTruthy()
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(summary?.parentElement?.hasAttribute('open')).toBe(false)
    fireEvent.click(summary!)
    fireEvent.mouseDown(document.body)
    expect(summary?.parentElement?.hasAttribute('open')).toBe(false)

    fireEvent.change(screen.getByLabelText('Tool name'), { target: { value: 'New Tool' } })
    fireEvent.change(screen.getByLabelText('Description'), { target: { value: 'A clear description.' } })
    fireEvent.change(screen.getByLabelText('Website or repository URL'), { target: { value: 'https://example.com/tool' } })
    fireEvent.click(screen.getByRole('button', { name: 'Publish tool' }))
    expect(await screen.findByText('Created tool')).toBeTruthy()
    const request = fetchMock.mock.calls.find(([path]) => path === '/api/tools')
    expect(request?.[1]).toMatchObject({
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Open-Practices': '1' },
      body: JSON.stringify({ name: 'New Tool', description: 'A clear description.', url: 'https://example.com/tool' }),
    })
    expect(fetchMock.mock.calls.find(([path]) => path === '/api/profile')?.[1]).toMatchObject({
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Open-Practices': '1' },
      body: JSON.stringify({ displayName: 'Riley Hart' }),
    })
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  })
})
