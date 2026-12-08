import { Agent } from '@atproto/api'
import { BrowserOAuthClient, buildLoopbackClientId, type OAuthSession } from '@atproto/oauth-client-browser'

const LINK_STATE = 'open-practices-link-atproto'
let clientPromise: Promise<BrowserOAuthClient> | null = null
let activeSession: OAuthSession | null = null
let oauthState: string | null = null

function clientId() {
  if (import.meta.env.DEV) return buildLoopbackClientId(window.location)
  return `${window.location.origin}/client-metadata.json`
}

async function oauthClient() {
  if (!clientPromise) clientPromise = BrowserOAuthClient.load({ clientId:clientId(), handleResolver:`${window.location.origin}/api/atproto` })
  try { return await clientPromise }
  catch (error) { clientPromise = null; throw error }
}

export async function initializeAtproto(): Promise<void> {
  try {
    const result = await (await oauthClient()).init()
    activeSession = result?.session ?? null
    oauthState = result?.state ?? null
  } catch {
    activeSession = null
    oauthState = null
  }
}

export function getAtprotoSession() { return activeSession }
export function getAtprotoOAuthState() { return oauthState }
export function clearAtprotoOAuthState() { oauthState = null }
export function isAtprotoLinkState(value: string | null) { return value === LINK_STATE }

export async function beginAtprotoLink(handle: string): Promise<void> {
  const client = await oauthClient()
  sessionStorage.setItem('open-practices-atproto-handle', handle.trim())
  await client.signInRedirect(handle.trim(), { state:LINK_STATE })
}

export async function finishAtprotoLink(request: typeof fetch = fetch): Promise<{ did: string; handle: string }> {
  const session = activeSession
  if (!session) throw new Error('Sign in to your AT Protocol account first.')
  const agent = new Agent(session)
  const handle = sessionStorage.getItem('open-practices-atproto-handle') || session.did
  const identity = await request('/api/atproto/link', {
    method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json',Accept:'application/json'},
    body:JSON.stringify({did:session.did}),
  })
  const challenge = await identity.json()
  if (!identity.ok) throw new Error(challenge.error || 'Could not verify this AT Protocol account.')
  await agent.com.atproto.repo.putRecord({
    repo:session.did, collection:challenge.collection, rkey:challenge.challengeId, validate:false,
    record:{$type:challenge.collection,did:session.did,handle,challenge:challenge.challenge,createdAt:new Date().toISOString()},
  })
  const verified = await request('/api/atproto/verify', {
    method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json',Accept:'application/json'},
    body:JSON.stringify({challengeId:challenge.challengeId}),
  })
  const value = await verified.json()
  if (!verified.ok) throw new Error(value.error || 'AT Protocol account ownership could not be verified.')
  try { await agent.com.atproto.repo.deleteRecord({repo:session.did,collection:challenge.collection,rkey:challenge.challengeId}) } catch { /* The verified nonce expires and has no publishing authority. */ }
  sessionStorage.removeItem('open-practices-atproto-handle')
  return {did:session.did,handle:value.handle || session.did}
}

export async function signOutAtproto(): Promise<void> {
  if (activeSession) await activeSession.signOut()
  activeSession = null
  oauthState = null
}

export async function syncAtprotoOutbox(request: typeof fetch = fetch): Promise<{ synced:number; pending:number; error?:string }> {
  const session = activeSession
  try {
    const statusResponse = await request('/api/atproto/status',{credentials:'same-origin',cache:'no-store'})
    const status = await statusResponse.json()
    if (!statusResponse.ok) throw new Error(status.error || 'Could not check AT Protocol status.')
    if (!session) return {synced:0,pending:status.pending || 0}
    if (!status.linked || status.did !== session.did) return {synced:0,pending:status.pending || 0}
    const response = await request('/api/atproto/outbox',{credentials:'same-origin',cache:'no-store'})
    const payload = await response.json()
    if (!response.ok) throw new Error(payload.error || 'Could not read queued records.')
    const agent = new Agent(session)
    let synced = 0
    for (const row of payload.items ?? []) {
      try {
        const written = await agent.com.atproto.repo.putRecord({repo:session.did,collection:row.collection,rkey:row.rkey,record:row.record,validate:false})
        const ack = await request('/api/atproto/ack',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify({id:row.id,uri:written.data.uri,cid:written.data.cid})})
        const ackValue = await ack.json()
        if (!ack.ok) throw new Error(ackValue.error || 'The published AT Protocol record could not be confirmed.')
        synced += 1
      } catch (cause) {
        const latest = await request('/api/atproto/status',{credentials:'same-origin',cache:'no-store'}).then(value => value.json()).catch(() => status)
        return {synced,pending:latest.pending ?? Math.max(0,(payload.items?.length ?? 0)-synced),error:cause instanceof Error ? cause.message : 'AT Protocol sync is waiting.'}
      }
    }
    const latest = await request('/api/atproto/status',{credentials:'same-origin',cache:'no-store'}).then(value => value.json())
    return {synced,pending:latest.pending ?? 0}
  } catch (cause) {
    return {synced:0,pending:0,error:cause instanceof Error ? cause.message : 'AT Protocol sync is waiting.'}
  }
}
