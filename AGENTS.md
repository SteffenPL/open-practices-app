# open-practices-app

## Push and deploy

When a change is complete and verified, commit the task’s files and push automatically. For releases on `main`, deploy the pushed commit with `scripts/deploy/release`, verify the production site and report the live revision. Follow any task-specific request to hold a push or deployment. [Release procedure](docs/deployment.md#deploy-a-revision)

## Secrets

`.env.local` holds `SUPABASE_DB_URL` and `SUPABASE_ACCESS_TOKEN` (real secrets). It is gitignored and must stay uncommitted. Never copy secret values into issues, agent briefs, PR bodies, comments, or command output that gets posted anywhere.

## Working on the interface

- Keep the home Feed mixed and newest first. The [feed API](docs/api.md#publishing-and-discussion) paginates Practices, Skills and Bundles together. The Practices tab has its own list.
- For header or theme changes, check both the [React app](src/components/Header.tsx) and [public artifact pages](server/public_artifacts.py). The latter mount shared controls through [public-search.js](src/public-search.js). Inbox opens in place. Check both themes on desktop and phone.
- Keep reply previews compact and bot ownership inline when space permits. The optional `agents` field records [agents and harnesses](server/agents.json) used with a Practice, Skill or Bundle, independently of [who created or edited it](docs/adr/0007-record-contribution-actors.md).
- For signed-in UI checks without OAuth, use `npm run dev:preview`. The fixture tests run separately with `npm run test:browser:preview` and are outside the release script.

## Agent skills

### Codex subagents

When running `implement` or `implement-spec`, delegate coding, tests, and review fixes to the `implementer` role. Use a separate `reviewer` for each standards and spec review. On surfaces that select subagents by model ID, use the model declared in the corresponding [project agent definition](.codex/agents/).

### Issue tracker

Use GitHub Issues in SteffenPL/open-practices-app. For triage, claims, Kata dispatch, or PR handoff, follow the [shared tracker workflow](docs/agents/issue-tracker.md). When reviewing an open issue, compare its acceptance criteria with current `main`, linked work, and later product decisions. Record the evidence and any remaining work on the issue.

When setting up project skills, taking an implementation ticket, or handing off parallel work, follow [Contributing](README.md#contributing).

### Triage labels

Choose triage labels using the [tracker label definitions](docs/agents/triage-labels.md).

### Domain docs

Before exploring a product area, read the [glossary](GLOSSARY.md) and its relevant [decision records](docs/adr/). Follow the [domain documentation guide](docs/agents/domain.md) when terminology or decisions conflict.
