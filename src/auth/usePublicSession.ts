import { useContext } from 'react'
import { PublicSessionContext } from './public-session-context'

export function usePublicSession() {
  const context = useContext(PublicSessionContext)
  if (!context) throw new Error('usePublicSession must be used inside PublicSessionProvider')
  return context
}
