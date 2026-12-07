"""SQLite connection and schema helpers shared by API modules."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def database_path() -> Path:
    return Path(os.environ.get("OPEN_PRACTICES_DB", ROOT / "data" / "open-practices.sqlite")).expanduser()


def get_db() -> sqlite3.Connection:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    initialize_schema(conn)
    return conn


def initialize_schema(conn: sqlite3.Connection) -> None:
    """Create the stable shared profile and practice tables if absent."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS profiles (
            id TEXT PRIMARY KEY,
            google_subject TEXT NOT NULL UNIQUE,
            display_name TEXT,
            github_handle TEXT,
            picture_url TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS practices (
            id TEXT PRIMARY KEY,
            author_profile_id TEXT NOT NULL REFERENCES profiles(id),
            body TEXT NOT NULL,
            published_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS practices_feed_order
            ON practices(published_at DESC, id DESC);
        """
    )
