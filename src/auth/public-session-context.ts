import { createContext } from 'react'

export interface PublicSession {
  signedIn: boolean
  loginAvailable: boolean
  displayName?: string | null
  avatarUrl?: string | null
}

export interface SessionContextValue {
  session: PublicSession | null
  loading: boolean
  setDisplayName: (displayName: string) => void
  refresh: () => Promise<void>
}

export const PublicSessionContext = createContext<SessionContextValue | null>(null)
