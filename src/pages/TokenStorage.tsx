import { useState } from 'react'
import { Button } from '../components/ui/button'
import { Tabs, TabsList, TabsTrigger, TabsContent } from '../components/ui/tabs'

const base = 'https://open-practices.exe.xyz'
const unix = `curl -fsSL ${base}/setup-token.sh | bash`
const commands = { macOS: unix, Linux: unix, Windows: `irm ${base}/setup-token.ps1 | iex` }

export function TokenStorage() {
  const [message, setMessage] = useState('')
  const platform = navigator.platform
  async function copyCommand(command: string) {
    try {
      await navigator.clipboard.writeText(command)
      setMessage('Command copied.')
    } catch {
      setMessage('Select and copy the command above.')
    }
  }

  return <section className="token-storage">
    <h3>Save your token</h3>
    <p>From the project directory, run the command and paste your token at the hidden prompt. It saves or replaces <code>./config/open-practices.json</code>. Keep this file out of version control.</p>
    <Tabs defaultValue={platform.startsWith('Win') ? 'Windows' : platform.startsWith('Mac') ? 'macOS' : 'Linux'} onValueChange={() => setMessage('')}>
      <TabsList aria-label="Operating system">{Object.keys(commands).map(os => <TabsTrigger key={os} value={os}>{os}</TabsTrigger>)}</TabsList>
      {Object.entries(commands).map(([os, command]) => <TabsContent key={os} value={os}>
        <div className="agent-setup-prompt"><code aria-label={os === 'Windows' ? 'PowerShell command' : 'Terminal command'}>{command}</code>
          <Button variant="outline" type="button" onClick={() => void copyCommand(command)}>Copy command</Button>
        </div>
        {os === 'Windows' && <small>Run in PowerShell.</small>}
      </TabsContent>)}
    </Tabs>
    {message && <p role="status">{message}</p>}
  </section>
}
