# open-practices-app

## Push and deploy

When a change is complete and verified, commit the task’s files and push automatically. For releases on `main`, deploy the pushed commit with `scripts/deploy/release`, verify the production site and report the live revision. Follow any task-specific request to hold a push or deployment. [Release procedure](docs/deployment.md#deploy-a-revision)

## Secrets

`.env.local` holds `SUPABASE_DB_URL` and `SUPABASE_ACCESS_TOKEN` (real secrets). It is gitignored and must stay uncommitted. Never copy secret values into issues, agent briefs, PR bodies, comments, or command output that gets posted anywhere.

## UI checks

For shared UI changes, check both the React app and [server-rendered artifact pages](server/public_artifacts.py). The release script skips `npm run test:browser:preview`.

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
