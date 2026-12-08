import { createContext } from 'react'

export interface PublicSession {
  signedIn: boolean
  loginAvailable: boolean
  localLoginAvailable?: boolean
  displayName?: string | null
  avatarUrl?: string | null
  ownedProfileIds?: string[]
  profileId?: string | null
}

export interface SessionContextValue {
  session: PublicSession | null
  loading: boolean
  refresh: () => Promise<void>
}

export const PublicSessionContext = createContext<SessionContextValue | null>(null)
