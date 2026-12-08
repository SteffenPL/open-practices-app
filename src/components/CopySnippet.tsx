import { useState } from 'react'
import { Button } from './ui/button'

export function CopySnippet({ text, label, action }: { text: string; label?: string; action: string }) {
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
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-muted/40 p-3">
      <code className="min-w-0 flex-auto text-sm break-all" aria-label={label}>{text}</code>
      <Button variant="outline" size="sm" type="button" onClick={() => void copy()}>{action}</Button>
    </div>
    {message && <p role="status" className="text-sm text-muted-foreground">{message}</p>}
  </div>
}
