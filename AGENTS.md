# open-practices-app

| Standing rule | Ruled | Issue | Review |
| --- | --- | --- | --- |
| Give every standing rule its ruling date, recording issue and next review date. | 2026-12-13 | [#66][66] | 2027-03-13 |
| Commit the task’s files and push automatically once verified. For releases on `main`, [deploy](docs/deployment.md#deploy-a-revision) the pushed commit with `scripts/deploy/release`, verify production and report the live revision. Honor task-specific holds on pushing or deploying. | 2026-12-08 | [#66][66] | 2027-03-13 |
| Keep `.env.local` gitignored and uncommitted. Never expose `SUPABASE_DB_URL`, `SUPABASE_ACCESS_TOKEN` or other secret values in issues, briefs, PRs, comments or shared output. | 2026-11-25 | [#66][66] | 2027-03-13 |
| Check shared UI changes in the React app and [server-rendered artifact pages](server/public_artifacts.py). The release script skips `npm run test:browser:preview`. | 2026-12-13 | [#66][66] | 2027-03-13 |
| For `implement` or `implement-spec`, delegate coding, tests and review fixes to the `implementer` role. Use a separate `reviewer` for each standards and spec review. When selecting by model ID, use the [project agent definition](.codex/agents/). | 2026-12-07 | [#66][66] | 2027-03-13 |
| Use GitHub Issues in SteffenPL/open-practices-app. | 2026-11-25 | [#66][66] | 2027-03-13 |
| Follow the [tracker workflow](docs/agents/issue-tracker.md) for triage, claims, Kata dispatch and PR handoff. Use the [triage label definitions](docs/agents/triage-labels.md). | 2026-12-09 | [#66][66] | 2027-03-13 |
| When reviewing an open issue, compare its acceptance criteria with current `main`, linked work and later product decisions. Record evidence and remaining work on the issue. | 2026-12-09 | [#66][66] | 2027-03-13 |
| Follow [Contributing](README.md#contributing) for project skill setup, implementation tickets and parallel handoffs. | 2026-12-07 | [#66][66] | 2027-03-13 |
| Before exploring a product area, read the [glossary](GLOSSARY.md) and relevant [decision records](docs/adr/). For conflicting terms or decisions, follow the [domain guide](docs/agents/domain.md). | 2026-12-09 | [#66][66] | 2027-03-13 |

[66]: https://github.com/SteffenPL/open-practices-app/issues/66
