import { useEffect, useRef, useState } from 'react'
import { Share2 } from 'lucide-react'
import './share-link.css'

/** Copies a permanent public app URL, with a selectable link if clipboard access is unavailable. */
export function ShareLink({ href, label = 'Share', ariaLabel = label }: { href: string; label?: string; ariaLabel?: string }) {
  const [copied, setCopied] = useState(false)
  const [manual, setManual] = useState(false)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const absoluteUrl = new URL(href, window.location.origin).href

  useEffect(() => {
    if (!copied) return
    const timeout = window.setTimeout(() => setCopied(false), 2000)
    return () => window.clearTimeout(timeout)
  }, [copied])

  useEffect(() => {
    if (!manual) return
    inputRef.current?.focus()
    inputRef.current?.select()
  }, [manual])

  async function share() {
    setCopied(false)
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Clipboard unavailable')
      await navigator.clipboard.writeText(absoluteUrl)
      setManual(false)
      setCopied(true)
      return
    } catch {
      setManual(true)
      return
    }
  }

  return <span className="share-link-control">
    <button ref={triggerRef} className="share-link-button" type="button" aria-label={ariaLabel} onClick={() => void share()}>
      <Share2 size={15} aria-hidden="true" /><span>{copied ? 'Copied' : label}</span>
    </button>
    {manual && <span className="share-link-fallback">
      <span>Copy this link</span>
      <input ref={inputRef} type="text" readOnly aria-label={`${ariaLabel} URL`} value={absoluteUrl} onFocus={event => event.currentTarget.select()} />
      <a href={absoluteUrl}>Open link</a>
      <button type="button" onClick={() => { setManual(false); window.setTimeout(() => triggerRef.current?.focus(), 0) }}>Close</button>
    </span>}
    {copied && <span className="share-link-status" role="status" aria-live="polite">Link copied</span>}
  </span>
}
