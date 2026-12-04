# Operating Open Practices

The production origin is `https://open-practices.exe.xyz`. The exe.dev HTTPS proxy forwards to nginx on port 3108. A systemd service runs Python on loopback port 3109. Only nginx and the Python standard library are required at runtime. The root disk holds the database separately from application releases.

## Deploy a revision

On a checkout with SSH access to the VM, Node 24, and Python 3.12, run `scripts/deploy/release`. It builds the committed revision in a clean directory, runs the frontend and backend tests, uploads the built files, restarts the service, and checks the public feed. Releases live under `/opt/open-practices/releases/<commit>`. The `current` symlink selects the active version. To switch back, run the target release's `scripts/deploy/install` as root on the VM with that release's absolute path.

For a fresh Ubuntu VM, install nginx and sqlite3, import the database first, deploy, and check the feed locally. Then run `ssh exe.dev share port open-practices 3108` and `ssh exe.dev share set-public open-practices`. Verify HTTPS from outside the VM with no cookies or credentials.

## Import the legacy project

Follow the [source export instructions](../scripts/migration/README.md) on the operator machine. The export uses the project configured on the old production website. The separate database URL in the operator environment belongs to another project.

For first deployment only, transfer the verified runtime database over SSH:

```sh
ssh open-practices.exe.xyz 'sudo install -d -m 0700 /var/lib/open-practices && sudo install -m 0600 /dev/stdin /var/lib/open-practices/app.sqlite' < ~/open-practices-migration/app.sqlite
```

Run the release installer to give the service group access to the database and its SQLite journal directory. For an existing deployment, follow the backup and restore procedure below. Keep raw archives on private operator storage. On the operator machine, use `python3 scripts/deploy/verify-public.py <source-snapshot.json>` to compare the migration baseline with a freshly imported instance. Subsequent profile edits and new publications legitimately change that baseline.

## Back up and restore

Run on the VM:

```sh
sudo /opt/open-practices/current/scripts/deploy/backup
```

The command writes a consistent SQLite backup, integrity checksum, and release path into a new mode-0700 directory under `/var/backups/open-practices`. Keep a copy on private storage off the VM. To restore, verify the checksum and integrity, stop the service, replace the database, and restart:

```sh
cd /var/backups/open-practices/<backup>
sha256sum -c SHA256SUMS
sqlite3 -readonly app.sqlite 'PRAGMA integrity_check;'
systemctl stop open-practices
install -o root -g open-practices -m 0660 app.sqlite /var/lib/open-practices/app.sqlite.next
mv -T /var/lib/open-practices/app.sqlite.next /var/lib/open-practices/app.sqlite
systemctl start open-practices
curl -fsS http://127.0.0.1:3109/api/practices >/dev/null
```

Run the restore commands in a root shell. Keep OAuth configuration separately in the operator's secret store.

## Google sign-in

Use a Google Cloud project with an **External** audience and create a **Web application** OAuth client in it. The project owner can be a work or personal Google account. Google's Personal mode only admits the account that created the project. If users receive `403 client_user_mismatch`, create the client in a separate External project, then replace both credentials below. [Google Auth Platform audience settings](https://support.google.com/cloud/answer/15549945?hl=en). Register this exact authorized redirect URI:

```text
https://open-practices.exe.xyz/auth/google/callback
```

Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `/etc/open-practices/google.env` on the VM, owned by root with mode 0600. Use one assignment per line. Restart `open-practices.service` and visit `https://open-practices.exe.xyz/auth/google/start` with a migrated Google account. Verify the redirect home and the Secure, HttpOnly session cookie. The flow uses OAuth authorization code with PKCE and checks the Google subject against the imported owner mapping. It returns 403 for an unmapped account. Sessions expire after one hour or a service restart. Migrated owners can update their display name, publish practices, and add catalog tools. The application takes the owner from the verified session. See [Google's web server OAuth guide](https://developers.google.com/identity/protocols/oauth2/web-server).

## Legacy deployment

The pre-migration Git revision is `2b9661e2a011bb26907f27ce20b08f75dc409417`. It contains the old deployment scripts, migrations, policies, and client. The original Supabase project remains available for recovery. The legacy VM keeps its existing authenticated proxy and release at `/srv/open-practices/releases/site.yRmGVYQL`. The updater timer has been disabled to prevent it from rebuilding the legacy site against the migrated branch.

To restore the previous website on `steffenpl-share.exe.xyz`, run as root:

```sh
cd /srv/open-practices/www
ln -sfn /srv/open-practices/releases/site.yRmGVYQL .rollback
mv -Tf .rollback open-practices
```

Keep the updater disabled while main targets the dedicated VM. Coordinate changes before reopening the legacy writer after rollback. The two databases are independent.
