import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { PracticePage } from './PracticePage'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  localStorage.clear()
})

describe('public practice detail', () => {
  it('loads and renders enriched practice data without an auth provider', async () => {
    localStorage.setItem('open-practices-install-os', 'linux')
    const practice = {
      id: 'practice-1', author_id: 'author-1', title: 'Use an example tool',
      body: 'Try #example-tool::review before you commit.', mention_format: true,
      image_path: null, image_url: null, source_url: 'https://raw.githubusercontent.com/acme/repo/main/practice.md',
      published_at: '2026-11-01T00:00:00.000Z', last_significant_at: '2026-11-01T00:00:00.000Z', updated_at: '2026-11-01T00:00:00.000Z',
      author: { id: 'author-1', display_name: 'Alex', avatar_url: null, created_at: '2026-10-01T00:00:00.000Z' },
      elements: [{ id: 'element-1', practice_id: 'practice-1', position: 0, name: 'Preparation', description: 'Get ready.', require_options: [], reject_options: [], options: [{
        id: 'option-1', element_id: 'element-1', position: 0, name: 'Install it', description: 'Install with the listed command.', tool_id: 'tool-1', tool: {
          id: 'tool-1', name: 'Example Tool', slug: 'example-tool', apm_id: 'acme/example-tool', description: 'A tool for reviews.',
          install_command: 'npm install example-tool', install_commands: { linux: 'npm install example-tool' },
          repo_url: 'https://github.com/acme/example-tool', website_url: null, urls: [], name_aliases: [], commands: [],
        },
      }] }],
      mentions: [{ position: 0, practice_id: 'practice-1', tool_id: 'tool-1', token: '#example-tool::review', install_command: null, notes: null, tool: {
        id: 'tool-1', name: 'Example Tool', slug: 'example-tool', apm_id: 'acme/example-tool', description: 'A tool for reviews.',
        install_command: 'npm install example-tool', install_commands: { linux: 'npm install example-tool' },
        repo_url: 'https://github.com/acme/example-tool', website_url: null, urls: [], name_aliases: [], commands: [], merged_into: null,
      } }],
    }
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => practice })
    vi.stubGlobal('fetch', fetchMock)

    render(<MemoryRouter initialEntries={['/practice/practice-1']}><Routes>
      <Route path="/practice/:id" element={<PracticePage />} />
    </Routes></MemoryRouter>)

    expect(await screen.findByText((_content, element) => element?.classList.contains('practice-key-message') ?? false)).toBeTruthy()
    expect(screen.queryByRole('heading', { name: 'Use an example tool' })).toBeNull()
    expect(screen.getByText((_content, element) => element?.classList.contains('practice-meta') ?? false)).toBeTruthy()
    expect(screen.queryByText('Preparation')).toBeNull()
    expect(screen.queryByText('Install it')).toBeNull()
    expect(screen.getByRole('link', { name: '#example-tool::review' }).getAttribute('href')).toBe('/tools/tool-1')
    expect(screen.getByRole('link', { name: 'github.com/acme/repo' }).getAttribute('href')).toBe('https://github.com/acme/repo')
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith('/api/practices/practice-1', { headers: { Accept: 'application/json' } }))
  })
})
