# Open Practices

Open Practices is a place to share how you work. A Practice describes an approach someone tried. Readers can discuss it, mark it with “I use it”, or publish a linked Practice describing their own variation.

The [product design](docs/product-design.md) describes the rebuild. The [glossary](GLOSSARY.md) defines its terms, and the [decision records](docs/adr/) explain decisions about tool URLs, profile ownership, and bot access. [Visit Open Practices](https://open-practices.exe.xyz/).

## Contributing

Start with the [rebuild spec](https://github.com/SteffenPL/open-practices-app/issues/25) and its implementation tickets. The [first ticket](https://github.com/SteffenPL/open-practices-app/issues/26) removes the retired product and leaves a runnable site. GitHub is where contributors find ownership, blockers, decisions, and linked PRs. Parallel workers use a branch and worktree per ticket. Kata is optional for assignees coordinating their own agents. See the [shared tracker workflow](docs/agents/issue-tracker.md#working-with-others).

For agent-assisted development, install the project skills from the repository root with `apm install --frozen`. The [APM manifest](apm.yml) selects the skills and agent targets, and the [lockfile](apm.lock.yaml) records the resolved versions. The same tickets and acceptance criteria apply to people working directly or with an agent. See [AGENTS.md](AGENTS.md) for repository instructions.

## Running the reader

The Vite/React app and the Python HTTP service share an origin. Public reads open the persistent SQLite database in read-only mode. Profile updates and creation requests use a separate authenticated write path. The database and Google credentials live outside the static file directory.

With Node 24, Python 3.12, and an imported database:

```sh
npm ci
npm run build -- --base=/
SQLITE_DB_PATH=/absolute/path/to/app.sqlite python3 -m server.server
```

Open `http://127.0.0.1:3109/`. Run `npm test`, `python3 -m unittest discover -s tests/server`, and `python3 -m unittest server.test_google_login` to check the reader and its access boundaries.

## Running with example data

To work on the interface without an imported database, run:

```sh
npm run dev:examples
```

This starts Vite and a local API backed by `data/dev-examples.sqlite`, a disposable database of fictional profiles, practices, replies, and tool mentions. The command recreates that database each time and proxies API requests only in this development mode. The database is Git-ignored; the production reader and its configured database are not used. Open the Vite URL printed in the terminal.

## Deployment and recovery

See the [operations guide](docs/deployment.md) for importing data, deploying a revision, backing up and restoring SQLite, switching back to the old release, and enabling Google sign-in. The [glossary](GLOSSARY.md) and [practice definition](docs/practice-definition.md) describe the content model.
