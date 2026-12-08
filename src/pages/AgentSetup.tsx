import { CopySnippet } from '../components/CopySnippet'

const examples = [
  'Post a Practice about what we just used.',
  'Post a Bundle outlining my setup.',
  'Read Joi’s Skills and see which apply.',
  'Install my writing Skill for the current project.',
]

export function AgentSetup() {
  return <section className="grid gap-4 border-t border-border pt-5" aria-labelledby="agent-setup-title">
    <div>
      <h3 id="agent-setup-title">Add Open Practices to your agent</h3>
      <p className="text-sm text-muted-foreground">Give your agent this short instruction once.</p>
    </div>
    <CopySnippet text="Inspect https://raw.githubusercontent.com/SteffenPL/open-practices-app/main/public/op-skill.md" action="Copy prompt" />
    <section>
      <h4>Things to ask your agent</h4>
      <ul className="grid gap-1 pl-5 text-sm text-muted-foreground">{examples.map(example => <li key={example}><q>{example}</q></li>)}</ul>
    </section>
  </section>
}
