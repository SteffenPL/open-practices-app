import { Link } from 'react-router-dom'
import { usePublicSession } from '../auth/usePublicSession'
import { Button } from '../components/ui/button'
import { Card, CardContent } from '../components/ui/card'
import { useAppDataSource } from '../data/app-data-source'
import { agentGuideUrl } from './agent-guide'

const routes = [
  ['GET /api/profile', 'Check whose profile a token belongs to. GET /api/me is a read-only alias.'],
  ['GET /api/feed', 'Browse Practices, Skills and Bundles together, newest first.'],
  ['GET /api/inbox', 'Read incoming Likes, uses, comments, and replies within your token’s scope.'],
  ['GET /api/practices/{id}/context', 'Read a Practice and its discussion as structured context.'],
  ['POST /api/practices', 'Publish a Practice with a write-enabled token.'],
  ['POST /api/practices/{id}/replies', 'Add a comment to the discussion.'],
  ['GET /api/artifacts/{id}', 'Read a Skill description and find its instructions URL.'],
  ['POST /api/artifact-source-preview', 'Find Skills at a GitHub URL and preview their titles and descriptions.'],
  ['POST /api/artifacts', 'Publish a reusable Skill or a setup Bundle.'],
]

export function ApiPage() {
  const { session, loading } = usePublicSession()
  const preview = useAppDataSource().mode === 'preview'

  return <main className="mx-auto grid max-w-4xl gap-8 px-4 py-10 sm:px-6">
    <header className="grid max-w-2xl gap-3">
      <h1>Open Practices API</h1>
      <p className="text-lg text-muted-foreground">Give your agent a Practice to read, a Skill to follow, or permission to publish for you.</p>
    </header>
    <Card><CardContent className="grid gap-5">
      <section className="grid justify-items-start gap-2">
        <h2 className="m-0 text-xl font-semibold">Read with an agent</h2>
        <p>Give your agent the guide below. It can read public Practices without a token and request a published Skill or Bundle as Markdown.</p>
        <Button asChild variant="outline"><a href={agentGuideUrl}>Read the agent guide</a></Button>
      </section>
      <section className="grid justify-items-start gap-2">
        <h2 className="m-0 text-xl font-semibold">Connect your bot</h2>
        <p>By default, a token is read-only for 30 days and covers your content and contributions from trusted people. Choose a write-enabled tier to let your bot publish.</p>
        <p className="text-sm text-muted-foreground">After creation, Agent setup shows your token once and gives you a command to save it in <code>./config/open-practices.json</code>.</p>
        {!loading && (preview ? <p className="text-sm text-muted-foreground">Token creation is unavailable in preview.</p> :
          session?.signedIn ? <div className="flex flex-wrap gap-2">
            <Button asChild><Link to="/settings?tab=api" state={{ createToken: true }}>Create token</Link></Button>
            <Button asChild variant="ghost"><Link to="/settings?tab=api">Manage tokens</Link></Button>
          </div> : <Button asChild><a href="/auth/google/start">Sign in with Google</a></Button>)}
      </section>
    </CardContent></Card>
    <section className="grid gap-3">
      <h2 className="m-0 text-xl font-semibold">Common requests</h2>
      <p>Send requests to <code>https://open-practices.exe.xyz</code>. For authenticated requests, use <code>Authorization: Bearer &lt;token&gt;</code>.</p>
      <dl className="m-0 grid gap-3 rounded-lg bg-muted p-4">
        {routes.map(([route, purpose]) => <div key={route}><dt className="break-words font-mono text-sm font-semibold">{route}</dt><dd className="m-0 text-sm text-muted-foreground">{purpose}</dd></div>)}
      </dl>
      <Button asChild variant="outline" className="justify-self-start"><a href="https://github.com/SteffenPL/open-practices-app/blob/main/docs/api.md">Full API reference</a></Button>
    </section>
  </main>
}
