# Open Practices

Open Practices is a place to share how you work. A Practice describes an approach someone tried. Readers can discuss it, mark it with “I use it”, or publish a linked Practice describing their own variation.

The [product design](docs/product-design.md) describes the rebuild. The [glossary](GLOSSARY.md) defines its terms, and the [decision records](docs/adr/) explain decisions about tool URLs, profile ownership, and bot access. [Visit Open Practices](https://open-practices.exe.xyz/).

Agent authors can find endpoints and a publish example in the [API guide](docs/api.md).

## Contributing

For new Skill and Bundle work, start with [the artifact spec](https://github.com/SteffenPL/open-practices-app/issues/41). For the original rebuild, see the [rebuild spec](https://github.com/SteffenPL/open-practices-app/issues/25) and its implementation tickets. The [first ticket](https://github.com/SteffenPL/open-practices-app/issues/26) removes the retired product and leaves a runnable site. GitHub is where contributors find ownership, blockers, decisions, and linked PRs. Parallel workers use a branch and worktree per ticket. Kata is optional for assignees coordinating their own agents. See the [shared tracker workflow](docs/agents/issue-tracker.md#working-with-others). For Git-managed Skills and Bundles, see [Git publishing](docs/git-publishing.md).

For agent-assisted development, install the project skills from the repository root with `apm install --frozen`. The [APM manifest](apm.yml) selects the skills and agent targets, and the [lockfile](apm.lock.yaml) records the resolved versions. The same tickets and acceptance criteria apply to people working directly or with an agent. See [AGENTS.md](AGENTS.md) for repository instructions.

## Run locally

You need Node 24, Python 3.12, npm, and the Python packages in `requirements.txt`. From a fresh checkout, install dependencies and start the app:

```sh
npm ci
python3 -m pip install -r requirements.txt
npm run dev:examples
```

This starts Vite and a local API with disposable empty state. The launcher sets `OPEN_PRACTICES_DB` to a database in a temporary directory that exists only while the command runs; the directory is removed when the servers stop. No import, persistent database, or OAuth credentials are needed. Open the Vite URL printed in the terminal. The feed starts empty while keeping the site shell, navigation, and sign-in entry point available.

To run the API directly with persistent local data, set `OPEN_PRACTICES_DB` to a durable SQLite path outside the repository and start the server:

```sh
OPEN_PRACTICES_DB="$HOME/open-practices-local.sqlite" python3 -m server.server
```

The direct server uses that database across restarts. Keep the example launcher for disposable data.

Run the production build and local checks with:

```sh
npm test
npm run build -- --base=/
npm run lint
python3 -m unittest discover -t . -s server -p 'test_*.py'
python3 -m unittest discover -s tests/server -p 'test_*.py'
```

### Open the signed-in editor

After `npm ci`, run `npm run dev:editor`. It opens the feed in your default browser as **Test writer**, with live reload and a blank composer. If the browser stays closed, open the local URL printed in the terminal. You can type and try formatting without Google credentials. You can attach a local image, try emoji, or mention Test writer. Publishing requires the full API. Press Ctrl+C to stop the preview.

### Browser tests

Install Chromium once after `npm ci`, then run the editor layout checks locally.

```sh
npx playwright install chromium
npm run test:browser
```

The browser suite checks the signed-in composer at desktop and phone widths. It uses a test session and runs without Google credentials. Pull requests run these checks alongside the component tests, server tests, lint, and production build. See [testing tools and skills](docs/research/testing-tools.md) for the Bombadil evaluation and [editor formatting](docs/rich-content-schema.md#what-authors-can-use) for the supported controls.

For an exploratory browser session, start the app with `npm run dev:examples`. In a second terminal, use the URL printed by Vite (shown below with its default port).

```sh
npx playwright-cli install-browser chromium
npx playwright-cli -s=feed open http://localhost:5173 --browser=chromium
npx playwright-cli -s=feed snapshot
npx playwright-cli -s=feed close
```

The CLI comes with `npm ci`. Agents get Microsoft’s companion `playwright-cli` skill through `apm install --frozen`. Prefix the skill’s commands with `npx` to use the project version.

## Deployment and recovery

See the [operations guide](docs/deployment.md) for deploying a revision, preserving and restoring existing backups, switching back to the old release, and configuring Google sign-in. The [glossary](GLOSSARY.md) and [product design](docs/product-design.md) describe the current product.
