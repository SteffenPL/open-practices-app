# open-practices-app

## Secrets

`.env.local` holds `SUPABASE_DB_URL` and `SUPABASE_ACCESS_TOKEN` (real secrets). It is gitignored and must stay uncommitted. Never copy secret values into issues, agent briefs, PR bodies, comments, or command output that gets posted anywhere.

## Agent skills

### Codex subagents

When running `implement` or `implement-spec`, delegate coding, tests, and review fixes to the `implementer` role. Use a separate `reviewer` for each standards and spec review. On surfaces that select subagents by model ID, use the model declared in the corresponding [project agent definition](.codex/agents/).

### Issue tracker

Use GitHub Issues in SteffenPL/open-practices-app. Before claiming a ticket, dispatching agents through Kata, or handing off a PR, follow the [shared tracker workflow](docs/agents/issue-tracker.md#working-with-others).

When setting up project skills, taking an implementation ticket, or handing off parallel work, follow [Contributing](README.md#contributing).

### Triage labels

Default triage label vocabulary: needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: root `GLOSSARY.md` + `docs/adr/`. See `docs/agents/domain.md`.

## Rebuild architecture

The Python HTTP server and SQLite provide the website API/read index. Google OAuth authenticates a site profile; AT Protocol identity is linked separately through browser OAuth and an ownership proof. New public records are written to a contributor's PDS by the browser client through a durable server outbox. Never describe SQLite storage as AT Protocol publication. Custom schemas live in `docs/lexicons/`; they are not publicly published and need an AppView for generic AT clients. See `docs/api.md` and the AT Protocol limitations in `README.md`.

Local preview: `npm ci && npm run dev:local` enables persistent local data and loopback-only local sign-in. Validate UI and API changes with `npm test`, `npm run build -- --base=/`, `npm run lint`, and both Python unittest commands in the README. Do not deploy automatically or point local development at production data.
