import { useState } from 'react'
import { Button } from '../components/ui/button'
import command from './save-access-token.sh?raw'

export function TokenStorage({ expanded }: { expanded: boolean }) {
  const [message, setMessage] = useState('')

  async function copyCommand() {
    try {
      await navigator.clipboard.writeText(command.trim())
      setMessage('Command copied.')
    } catch {
      setMessage('Select and copy the command below.')
    }
  }

  return <details className="token-storage bot-api-help" open={expanded}>
    <summary>Save a token on your agent’s machine</summary>
    <p>Run this command in a macOS or Linux terminal where your agent runs. At the hidden prompt, paste the token and press Enter.</p>
    <p>It replaces the local default token in <code>~/.config/open-practices/token</code> using owner-only permissions. If you set <code>XDG_CONFIG_HOME</code>, the file goes under that directory instead.</p>
    <Button variant="outline" type="button" onClick={() => void copyCommand()}>Copy setup command</Button>
    <span role="status">{message}</span>
    <pre><code>{command.trim()}</code></pre>
  </details>
}
