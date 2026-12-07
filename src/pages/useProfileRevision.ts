import { useEffect, useState } from 'react'

const activityEvent = 'open-practices:activity-changed'

export function notifyProfileActivity() {
  window.dispatchEvent(new Event(activityEvent))
}

/** A use toggle or deletion can change several collections on the active profile. */
export function useProfileRevision() {
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const changed = () => setRevision(current => current + 1)
    window.addEventListener(activityEvent, changed)
    return () => window.removeEventListener(activityEvent, changed)
  }, [])
  return revision
}
