# Operating Open Practices

The production origin is `https://open-practices.exe.xyz`. The exe.dev HTTPS proxy forwards to nginx on port 3108. A systemd service runs Python on loopback port 3109. Releases live under `/opt/open-practices/releases/<commit>` and `current` selects the active release. The application starts with empty state and does not import or read the retired catalog database.

## Deploy a revision

On a checkout with SSH access to the existing VM, Node 24, and Python 3.12, run `scripts/deploy/release`. It builds the committed revision in a clean directory, runs the project checks, uploads the built files, restarts the service, and verifies the site and empty feed locally on the VM. The installer leaves `/var/lib/open-practices/app.sqlite` untouched; if that database exists, it creates a private backup before changing releases so an older release can still be recovered.

The deployed host and proxy configuration are already in place. Do not rerun VM or proxy provisioning as part of an application release. Releases can be switched back by running the target release's `scripts/deploy/install` as root on the VM with that release's absolute path.

## Back up and restore the retained database

The app no longer reads the old SQLite database. Keep it and its backups intact for recovery of earlier releases. To make a consistent backup on the VM:

```sh
sudo /opt/open-practices/current/scripts/deploy/backup
```

The command creates a mode-0700 directory under `/var/backups/open-practices`, containing a SQLite backup, its release path, and a SHA-256 checksum. It checks SQLite integrity before returning; keep a copy in private operator storage away from the VM.

To restore that database for a prior release, verify it first and install it while the service is stopped:

```sh
cd /var/backups/open-practices/<backup>
sha256sum -c SHA256SUMS
sqlite3 -readonly app.sqlite 'PRAGMA integrity_check;'
systemctl stop open-practices
install -o root -g open-practices -m 0660 app.sqlite /var/lib/open-practices/app.sqlite.next
mv -T /var/lib/open-practices/app.sqlite.next /var/lib/open-practices/app.sqlite
systemctl start open-practices
```

Run restore commands in a root shell. Keep OAuth configuration separately in the operator's secret store.

## Google sign-in

Use a Google Cloud project with an **External** audience and create a **Web application** OAuth client. Register this redirect URI:

```text
https://open-practices.exe.xyz/auth/google/callback
```

Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `/etc/open-practices/google.env` on the VM, owned by root with mode 0600. Use one assignment per line. Restart `open-practices.service` and visit `https://open-practices.exe.xyz/auth/google/start`. Verify that sign-in returns to the site and that sign-out clears the session. See [Google's web server OAuth guide](https://developers.google.com/identity/protocols/oauth2/web-server).

## Recover the previous website

The previous application remains in Git revision `2b9661e2a011bb26907f27ce20b08f75dc409417`. The legacy VM keeps its authenticated proxy and release at `/srv/open-practices/releases/site.yRmGVYQL`. Its updater timer remains disabled so it cannot rebuild the old site from this branch.

To restore the previous website on `steffenpl-share.exe.xyz`, run as root:

```sh
cd /srv/open-practices/www
ln -sfn /srv/open-practices/releases/site.yRmGVYQL .rollback
mv -Tf .rollback open-practices
```

Keep the updater disabled while main targets the dedicated VM. Coordinate before reopening the legacy writer after rollback. The old and current runtime data are independent.
