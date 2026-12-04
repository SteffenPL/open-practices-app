export function googleSignInHref(returnTo: 'practice' | 'tool'): string {
  return `/auth/google/start?returnTo=${returnTo}`
}
