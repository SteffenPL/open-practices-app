# Open Practices

Open Practices is a shared notebook for how people work with AI: short Practices, reusable Skills, and prompt Bundles. People can respond in a linked Practice, comment on a Practice, and mark Practices and artifacts as liked or used. The interface takes inspiration from the generous typography and quiet editorial pacing of [Henkaku Center](https://www.henkaku.center/en/), with its own visual identity.

## Run locally

Requires Node 24, Python 3.12, and npm.

```sh
npm ci
npm run dev:local
```

Open the Vite URL printed in the terminal. This starts a persistent local SQLite database under `data/` and enables a loopback-only **Local sign in** shortcut. For real sign-in, configure the existing Google OAuth environment variables and use `npm run dev:examples` for disposable data, or configure a local callback for persistent development. The production Google callback and deployment settings are retained; no deployment files or live data were changed.

To check the project:

```sh
npm test
npm run build -- --base=/
npm run lint
python3 -m unittest discover -t . -s server -p 'test_*.py'
python3 -m unittest discover -s tests/server -p 'test_*.py'
```

## Architecture

The Python standard-library HTTP server provides same-origin APIs and Google OAuth sessions. SQLite stores the site's searchable/read model and a durable AT Protocol outbox. Google authenticates the human to this site; it is not an AT identity. In Settings, the person separately signs in to an AT account through the official browser OAuth client. A short-lived proof record written to that account's PDS proves DID ownership. Browser OAuth keys and DPoP credentials remain in browser storage.

New Practice, Skill, Bundle, and reaction records are queued transactionally with local writes. The browser publishes queued records to the linked DID's PDS using `com.atproto.repo.putRecord`; the server verifies each public repository record before acknowledging it. Public readers and AI agents use documented same-origin JSON interfaces. GitHub-backed Skills and Bundles fetch public `README.md`, `AGENTS.md`, then `SKILL.md` when available; fetched text is shown as untrusted plain text with source and revision links.

### AT Protocol limitations

The custom Lexicons in `docs/lexicons/` are local project definitions and are not DNS-published or registered in a public schema directory. Records are genuine AT repository records, but generic AT clients will not discover/render these custom collections without published Lexicons and an AppView. SQLite remains the website's read/query index; it is not the AT network. Content currently syncs from the browser outbox after an AT OAuth session exists. Losing browser storage can require signing into AT again; there is no server-side OAuth session or background publisher. PDS publication errors remain queued for retry. External record synchronization and deletion propagation beyond records written here are not implemented.

The current npm audit reports 16 high severity findings through the AT Protocol SDK's Zod 3 dependency. The advisory's patched threshold is Zod 4.6.6, but the SDK declares Zod 3 compatibility and npm reports no supported fix. Keep this branch out of production until the SDK dependency chain can move to a compatible patched release or a reviewed workaround is available.

See [API and agent access](docs/api.md), [deployment operations](docs/deployment.md), and [repository guidance](AGENTS.md).
