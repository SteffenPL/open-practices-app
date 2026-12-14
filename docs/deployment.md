# Operating Open Practices

The production origin is `https://open-practices.exe.xyz`. The exe.dev HTTPS proxy forwards to nginx on port 3108. Nginx passes the public host and HTTPS scheme to the application and accepts request bodies up to 1,050,000 bytes for rich Practice content. A systemd service runs Python on loopback port 3109. Releases live under `/opt/open-practices/releases/<commit>` and `current` selects the active release. The application stores its data in a dedicated SQLite database. The service manager creates its private state directory before startup.

## Deploy a revision

On a checkout with SSH access to the existing VM, Node 24, and Python 3.12, run `scripts/deploy/release`. The local build machine needs Chromium’s system libraries for the browser regression tests. On a fresh Linux build machine, run `npm ci` and `npx playwright install --with-deps chromium` once. The release script installs the pinned browser when needed and runs the tests before upload. It builds the committed revision in a clean directory, runs the project checks, uploads the built files, restarts the service, and verifies the site and feed response locally on the VM. The installer leaves `/var/lib/open-practices/app.sqlite` untouched; if that database exists, it creates a private backup before changing releases so an older release can still be recovered.

The deployed host and proxy configuration are already in place. Do not rerun VM or proxy provisioning as part of an application release. Releases can be switched back by running the target release's `scripts/deploy/install` as root on the VM with that release's absolute path.

## Back up and restore

The active database is `/var/lib/open-practices-rebuild/open-practices.sqlite`. The backup command snapshots it and the previous application’s database when present. To make a consistent backup on the VM:

```sh
sudo /opt/open-practices/current/scripts/deploy/backup
```

The command creates a mode-0700 directory under `/var/backups/open-practices`, containing a SQLite backup, its release path, and a SHA-256 checksum. It checks SQLite integrity before returning; keep a copy in private operator storage away from the VM.

To restore the active database, verify the snapshot and stop the service before replacing it. For a prior release that reads the legacy database, use its corresponding database name and directory.

```sh
cd /var/backups/open-practices/<backup>
sha256sum -c SHA256SUMS
sqlite3 -readonly open-practices.sqlite 'PRAGMA integrity_check;'
systemctl stop open-practices
db=/var/lib/open-practices-rebuild/open-practices.sqlite
sqlite3 "$db" ".restore open-practices.sqlite"
chown open-practices:open-practices "$db"
chmod 0600 "$db"
systemctl start open-practices
```

Run restore commands in a root shell. Keep OAuth configuration separately in the operator's secret store.

## Semantic search

The production service reads `LUNAROUTE_API_KEY` from the root-owned file `/etc/open-practices/lunaroute.env` (mode 0600) through the systemd drop-in `open-practices.service.d/lunaroute.conf`. Restart the service after rotating the key. Keep the key outside the checkout and browser environment. The application sends search text and public content excerpts to LunaRoute for embeddings. Without a key, text search uses keywords. URL lookup stays local.

The service refreshes contribution embeddings in the background at startup and after publication or editing. The SQLite database retains these vectors across deployments. A search can fill missing entries if the provider was unavailable earlier. Query embeddings stay in the process cache and disappear on restart. No manual rebuild is needed for a normal release.

## Google sign-in

Use a Google Cloud project with an **External** audience and create a **Web application** OAuth client. Register this redirect URI:

```text
https://open-practices.exe.xyz/auth/google/callback
```

Sign-in and linking request `openid profile` to populate optional display-name and picture defaults when Google supplies them. [Google OpenID Connect scopes](https://developers.google.com/identity/openid-connect/openid-connect#obtaininguserprofileinformation).

Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `/etc/open-practices/google.env` on the VM, owned by root with mode 0600. Use one assignment per line. Restart `open-practices.service` and visit `https://open-practices.exe.xyz/auth/google/start`. Verify that sign-in returns to the site and that sign-out clears the session. See [Google's web server OAuth guide](https://developers.google.com/identity/protocols/oauth2/web-server).

## GitHub account verification

Create a separate GitHub OAuth app for verifying control of public GitHub logins. Register this exact callback URL:

```text
https://open-practices.exe.xyz/auth/github/claim/callback
```

Set `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET` in `/etc/open-practices/google.env` as separate assignments from the Google OAuth values. The service uses these credentials only for the GitHub account claim flow. Keep the environment file root-owned with mode 0600, then restart `open-practices.service` and verify the account claim flow.

## Recover the previous website

The previous application remains in Git revision `2b9661e2a011bb26907f27ce20b08f75dc409417`. The legacy VM keeps its authenticated proxy and release at `/srv/open-practices/releases/site.yRmGVYQL`. Its updater timer remains disabled so it cannot rebuild the old site from this branch.

To restore the previous website on `steffenpl-share.exe.xyz`, run as root:

```sh
cd /srv/open-practices/www
ln -sfn /srv/open-practices/releases/site.yRmGVYQL .rollback
mv -Tf .rollback open-practices
```

Keep the updater disabled while main targets the dedicated VM. Coordinate before reopening the legacy writer after rollback. The old and current runtime data are independent.
