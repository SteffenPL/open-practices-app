import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { AgentSetup } from './AgentSetup'

describe('agent setup prompt', () => {
  it('points agents to the public skill file and gives example requests', () => {
    render(<AgentSetup />)

    expect(screen.getByText('Inspect https://raw.githubusercontent.com/SteffenPL/open-practices-app/main/public/op-skill.md')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Copy prompt' })).toBeTruthy()
    expect(screen.getByText('Post a Practice about what we just used.')).toBeTruthy()
    expect(screen.getByText('Post a Bundle outlining my setup.')).toBeTruthy()
    expect(screen.getByText('Read Joi’s Skills and see which apply.')).toBeTruthy()
    expect(screen.getByText('Install my writing Skill for the current project.')).toBeTruthy()
  })
})
