import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { PublicSessionProvider } from '../auth/PublicSessionProvider'
import { Header } from '../components/Header'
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
    expect(screen.getByRole('link', { name: 'New practice' })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'New tool' }).getAttribute('href')).toBe('/tools/new')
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
