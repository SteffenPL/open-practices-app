# open-practices-app

## Push and deploy

When a change is complete and verified, commit the task’s files and push automatically. For releases on `main`, deploy the pushed commit with `scripts/deploy/release`, verify the production site and report the live revision. Follow any task-specific request to hold a push or deployment. [Release procedure](docs/deployment.md#deploy-a-revision)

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
