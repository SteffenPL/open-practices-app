import { CopySnippet } from '../components/CopySnippet'
import { Tabs, TabsList, TabsTrigger, TabsContent } from '../components/ui/tabs'

const base = 'https://open-practices.exe.xyz'
const unix = `curl -fsSL ${base}/setup-token.sh | bash`
const commands = { macOS: unix, Linux: unix, Windows: `irm ${base}/setup-token.ps1 | iex` }

export function TokenStorage() {
  const platform = navigator.platform
  return <section className="grid min-w-0 gap-3">
    <h3>Save your token</h3>
    <p className="text-sm text-muted-foreground">From the project directory, run the command and paste your token at the hidden prompt. It saves or replaces <code>./config/open-practices.json</code>. Keep this file out of version control.</p>
    <Tabs defaultValue={platform.startsWith('Win') ? 'Windows' : platform.startsWith('Mac') ? 'macOS' : 'Linux'}>
      <TabsList aria-label="Operating system">{Object.keys(commands).map(os => <TabsTrigger key={os} value={os}>{os}</TabsTrigger>)}</TabsList>
      {Object.entries(commands).map(([os, command]) => <TabsContent key={os} value={os}>
        <CopySnippet text={command} label={os === 'Windows' ? 'PowerShell command' : 'Terminal command'} action="Copy command" />
        {os === 'Windows' && <small>Run in PowerShell.</small>}
      </TabsContent>)}
    </Tabs>
  </section>
}
