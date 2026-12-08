import { Check, Copy } from 'lucide-react'
import { useState } from 'react'
import { Button } from './ui/button'

export function CopySnippet({ text, label, action, compact = false }: { text: string; label?: string; action: string; compact?: boolean }) {
  const [message, setMessage] = useState('')
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setMessage('Copied.')
    } catch {
      setMessage('Select and copy the text above.')
    }
  }
  return <div className="grid gap-2">
    <div className={compact ? "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2 rounded-md bg-muted px-3 py-2" : "flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-muted/40 p-3"}>
      <code className="min-w-0 flex-auto text-sm break-all" aria-label={label}>{text}</code>
      <Button variant={compact ? 'ghost' : 'outline'} size={compact ? 'icon-sm' : 'sm'} type="button" aria-label={action} title={action} onClick={() => void copy()}>
        {compact ? (message === 'Copied.' ? <Check /> : <Copy />) : action}
      </Button>
    </div>
    {message && <p role="status" className={compact && message === 'Copied.' ? 'sr-only' : 'text-sm text-muted-foreground'}>{message}</p>}
  </div>
}
