#!/usr/bin/env python3
"""Start Vite with a disposable, local-only SQLite example dataset."""
from __future__ import annotations

import os
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "dev-examples.sqlite"
API_PORT = 3110

AUTHORS = [
    ("10000000-0000-4000-8000-000000000001", "Mira Chen"),
    ("10000000-0000-4000-8000-000000000002", "Jonas Weber"),
    ("10000000-0000-4000-8000-000000000003", "Asha Patel"),
    ("10000000-0000-4000-8000-000000000004", "Leo Martin"),
]

POSTS = [
    ("20000000-0000-4000-8000-000000000001", 0,
     "I keep a tiny `notes.md` beside each project and add one line whenever I make a decision. Before opening a pull request, I turn those notes into a short summary. It saves me from reconstructing the reasoning later."),
    ("20000000-0000-4000-8000-000000000002", 1,
     "My terminal starts with the same three panes every morning: the app, its test watcher, and a scratch shell. I use [tmux](https://github.com/tmux/tmux) to restore that layout, so I can close the laptop without losing my place."),
    ("20000000-0000-4000-8000-000000000003", 2,
     "For a tricky bug, I write down what I expected, what happened, and the smallest step that reproduces it. Then I change one thing at a time. The written trail makes it much easier to ask someone else for help."),
    ("20000000-0000-4000-8000-000000000004", 3,
     "I review long documents in two passes. First I mark claims that need evidence; then I check whether each source supports the exact sentence. Keeping those passes separate helps me catch confident but unsupported wording."),
    ("20000000-0000-4000-8000-000000000005", 0,
     "At the end of a coding session, I leave a short handoff: the current state, the next useful action, and anything that still feels uncertain. It lets me restart quickly the next day, even after switching projects."),
    ("20000000-0000-4000-8000-000000000006", 1,
     "When I explore a new library, I make a small throwaway example before adding it to the main app. I keep the example focused on one question, like how errors are reported or whether keyboard input works."),
    ("20000000-0000-4000-8000-000000000007", 2,
     "I keep recurring team decisions in a shared log with the date and a link to the discussion. When a decision changes, I add a new entry instead of silently editing the old one. The history helps new teammates understand why."),
    ("20000000-0000-4000-8000-000000000008", 3,
     "Before a release, I ask someone who did not build the feature to follow the main path using only the interface. I watch where they pause and fix the confusing labels before polishing small visual details."),
]


def seed_database() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    DB_PATH.unlink(missing_ok=True)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    stamp = lambda days: (now - timedelta(days=days)).isoformat().replace("+00:00", "Z")

    with sqlite3.connect(DB_PATH) as db:
        db.executescript("""
          CREATE TABLE profiles(id TEXT PRIMARY KEY, display_name TEXT NOT NULL, avatar_url TEXT, created_at TEXT NOT NULL);
          CREATE TABLE practices(id TEXT PRIMARY KEY, author_id TEXT NOT NULL, body TEXT NOT NULL, image_path TEXT,
            source_url TEXT, published_at TEXT, last_significant_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            mention_format INTEGER, install_overrides TEXT);
          CREATE TABLE tools(id TEXT PRIMARY KEY, apm_id TEXT, repo_url TEXT, name TEXT NOT NULL, description TEXT,
            slug TEXT, website_url TEXT, install_command TEXT, install_commands TEXT, updated_at TEXT,
            merged_into TEXT, urls TEXT, name_aliases TEXT, commands TEXT);
          CREATE TABLE practice_tool_mentions(practice_id TEXT NOT NULL, position INTEGER NOT NULL,
            tool_id TEXT NOT NULL, token TEXT NOT NULL, PRIMARY KEY(practice_id, position));
          CREATE TABLE practice_tool_setups(practice_id TEXT NOT NULL, tool_id TEXT NOT NULL,
            install_command TEXT, notes TEXT, PRIMARY KEY(practice_id, tool_id));
          CREATE TABLE comments(id TEXT PRIMARY KEY, practice_id TEXT NOT NULL, author_id TEXT NOT NULL,
            body TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
          CREATE TABLE practice_reactions(practice_id TEXT NOT NULL, owner_id TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(practice_id, owner_id));
          CREATE TABLE saved_practices(practice_id TEXT NOT NULL, owner_id TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(practice_id, owner_id));
        """)
        db.executemany("INSERT INTO profiles VALUES(?,?,NULL,?)", [(id_, name, stamp(60)) for id_, name in AUTHORS])
        for index, (post_id, author_index, body) in enumerate(POSTS):
            published = stamp(index // 2)
            db.execute("INSERT INTO practices VALUES(?,?,?,NULL,NULL,?,?,?,0,'{}')",
                       (post_id, AUTHORS[author_index][0], body, published, published, published))
        db.execute("""INSERT INTO tools(id,apm_id,repo_url,name,description,slug,website_url,install_command,
          install_commands,updated_at,merged_into,urls,name_aliases,commands)
          VALUES(?,NULL,?,?,?,?,NULL,NULL,'{}',?,NULL,?,?,?)""",
          ("30000000-0000-4000-8000-000000000001", "https://github.com/tmux/tmux",
           "tmux", "Terminal multiplexer", "tmux", stamp(4), '["https://github.com/tmux/tmux"]', '[]', '[]'))
        db.execute("INSERT INTO practice_tool_mentions VALUES(?,?,?,?)",
                   (POSTS[1][0], 0, "30000000-0000-4000-8000-000000000001", "tmux"))
        db.execute("INSERT INTO practice_tool_setups VALUES(?,?,?,?)",
                   (POSTS[1][0], "30000000-0000-4000-8000-000000000001", None, "Restores my three-pane workspace."))
        db.execute("INSERT INTO comments VALUES(?,?,?,?,?,?)",
                   ("40000000-0000-4000-8000-000000000001", POSTS[0][0], AUTHORS[1][0],
                    "I started doing this for design decisions too. A small note is easier to keep current than a long document.", stamp(0), stamp(0)))
        db.execute("INSERT INTO practice_reactions VALUES(?,?,?)",
                   (POSTS[0][0], AUTHORS[2][0], stamp(0)))
    DB_PATH.chmod(0o600)


def main() -> int:
    npm = shutil.which("npm")
    if not npm:
        print("npm is required to run the Vite development server.", file=sys.stderr)
        return 1
    seed_database()
    env = os.environ.copy()
    env["SQLITE_DB_PATH"] = str(DB_PATH)
    env["PORT"] = str(API_PORT)
    env["OPEN_PRACTICES_DEV_API"] = "1"
    api = subprocess.Popen([sys.executable, "-m", "server.server"], cwd=ROOT, env=env)
    vite = None
    try:
        for _ in range(50):
            if api.poll() is not None:
                raise RuntimeError("The local example API failed to start.")
            try:
                with socket.create_connection(("127.0.0.1", API_PORT), timeout=0.1):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("The local example API did not become ready.")
        vite = subprocess.Popen([npm, "run", "dev", "--", "--host", "127.0.0.1"], cwd=ROOT, env=env)
        print("Example data is isolated in data/dev-examples.sqlite (this file is ignored by Git).")
        print("Open the Vite URL shown above. Stop both local servers with Ctrl+C.", flush=True)
        return vite.wait()
    except KeyboardInterrupt:
        return 0
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    finally:
        if vite is not None and vite.poll() is None:
            vite.send_signal(signal.SIGTERM)
            vite.wait()
        if api.poll() is None:
            api.send_signal(signal.SIGTERM)
            api.wait()


if __name__ == "__main__":
    raise SystemExit(main())
