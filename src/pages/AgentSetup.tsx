import { Button } from '../components/ui/button'
import { useState } from 'react'
import './agent-setup.css'

const examples = [
  'Post a Practice about what we just used.',
  'Post a Bundle outlining my setup.',
  'Read Joi’s Skills and see which apply.',
  'Install my writing Skill for the current project.',
]

export function AgentSetup() {
  const [copied, setCopied] = useState(false)
  const [copyError, setCopyError] = useState(false)
  const prompt = `Inspect ${window.location.origin}/op-skill.md`

  async function copyPrompt() {
    try {
      await navigator.clipboard.writeText(prompt)
      setCopied(true)
      setCopyError(false)
      window.setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
      setCopyError(true)
    }
  }

  return <section className="agent-setup" aria-labelledby="agent-setup-title">
    <div className="agent-setup-heading">
      <h3 id="agent-setup-title">Add Open Practices to your agent</h3>
      <p>Give your agent this short instruction once.</p>
    </div>
    <div className="agent-setup-prompt">
      <code>{prompt}</code>
      <Button variant="outline" type="button" onClick={() => void copyPrompt()}>{copied ? 'Copied' : 'Copy prompt'}</Button>
    </div>
    {copyError && <p role="status" className="agent-setup-copy-error">Select the prompt text to copy it.</p>}
    <section className="agent-setup-examples">
      <h4>Things to ask your agent</h4>
      <ul>{examples.map(example => <li key={example}><q>{example}</q></li>)}</ul>
    </section>
  </section>
}
