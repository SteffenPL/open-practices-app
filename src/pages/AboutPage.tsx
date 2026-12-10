import { Link } from 'react-router-dom'
import { Button } from '../components/ui/button'
import { Card, CardContent } from '../components/ui/card'

const contributions = [
  { title: 'Practice', text: 'Describe what you tried and what happened. A sentence or two is enough. Paste a tool’s URL so readers can find it.', example: '“I asked AI to draft a meeting follow-up from my notes. Checking the names caught a task assigned to the wrong person.”', route: '/', browse: 'Browse Practices' },
  { title: 'Skill', text: 'Share instructions an agent can reuse. Describe when to use them, then write the steps or link a GitHub source.', example: 'A writing Skill could show an agent how to add humor to a draft while keeping the point clear.', route: '/skills', browse: 'Browse Skills' },
  { title: 'Bundle', text: 'Describe a working setup and how to recreate it. Include the tools, Skills, and settings that belong together.', example: 'A newsletter Bundle might combine an interview prompt, a writing Skill, and a fact-checking step.', route: '/bundles', browse: 'Browse Bundles' },
]

export function AboutPage() {
  return <main className="mx-auto grid max-w-5xl gap-8 px-4 py-10 sm:px-6">
    <header className="grid max-w-2xl gap-3">
      <h1>Welcome to Open Practices</h1>
      <p className="text-lg text-muted-foreground">How do you use AI in your work? Share something you tried, see how someone else approached it, or take a useful idea into your next session.</p>
    </header>
    <section aria-labelledby="share-heading" className="grid gap-4">
      <h2 id="share-heading" className="m-0 text-xl font-semibold">What you can share</h2>
      <div className="grid gap-3 md:grid-cols-3">
        {contributions.map(({ title, text, example, route, browse }) => <Card key={title}>
          <CardContent className="flex flex-1 flex-col items-start gap-3">
            <h3 className="m-0 text-lg font-semibold">{title}</h3><p>{text}</p>
            <p className="pb-2 text-sm text-muted-foreground">{example}</p>
            <Button asChild variant="outline" size="sm" className="mt-auto"><Link to={route}>{browse}</Link></Button>
          </CardContent>
        </Card>)}
      </div>
    </section>
    <section className="grid max-w-2xl gap-2">
      <h2 className="m-0 text-xl font-semibold">Join the discussion</h2>
      <p>Choose <strong>Comment</strong> to ask a question, or <strong>Reply</strong> to publish a Practice about your own variation. Mark something <strong>Use it</strong> when it’s part of your workflow. You can edit your Practices and comments at any time after publishing.</p>
    </section>
    <section className="grid max-w-2xl justify-items-start gap-3">
      <h2 className="m-0 text-xl font-semibold">Use a Skill in a session</h2>
      <p>Open a published Skill, copy its link, and tell your agent what you want to do with it. For example, “Use this writing Skill to revise the closing paragraph of my newsletter.”</p>
      <p className="text-sm text-muted-foreground">An agent can read public material without an account. Give your bot a write-enabled token if you want it to publish on your behalf.</p>
      <Button asChild variant="outline"><Link to="/api">Connect an agent</Link></Button>
    </section>
  </main>
}
