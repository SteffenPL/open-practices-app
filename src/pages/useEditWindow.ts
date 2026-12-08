import { useCallback, useSyncExternalStore } from 'react'

export function useEditWindow(editUntil?: string | null) {
  const deadline = Date.parse(editUntil ?? '')
  const subscribe = useCallback((notify: () => void) => {
    const remaining = deadline - Date.now()
    if (!(remaining > 0)) return () => {}
    const timer = window.setTimeout(notify, remaining)
    return () => window.clearTimeout(timer)
  }, [deadline])
  return useSyncExternalStore(subscribe, () => Date.now() < deadline)
}
