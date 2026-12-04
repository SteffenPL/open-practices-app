# Open Practices

[Browse published practices](https://open-practices.exe.xyz/) and their tools without signing in. Each practice keeps its original author, installation notes, and links. The public site supports reading, searching, and copying commands. Sign in with a migrated Google account to publish a practice, create a catalog tool, or change your public display name in the account menu.

## Running the reader

The Vite/React app and the Python HTTP service share an origin. Public reads open the persistent SQLite database in read-only mode. Profile updates and creation requests use a separate authenticated write path. The database and Google credentials live outside the static file directory.

With Node 24, Python 3.12, and an imported database:

```sh
npm ci
npm run build -- --base=/
SQLITE_DB_PATH=/absolute/path/to/app.sqlite python3 -m server.server
```

Open `http://127.0.0.1:3109/`. Run `npm test`, `python3 -m unittest discover -s tests/server`, and `python3 -m unittest server.test_google_login` to check the reader and its access boundaries.

## Deployment and recovery

See the [operations guide](docs/deployment.md) for importing data, deploying a revision, backing up and restoring SQLite, switching back to the old release, and enabling Google sign-in. The [glossary](GLOSSARY.md) and [practice definition](docs/practice-definition.md) describe the content model.
