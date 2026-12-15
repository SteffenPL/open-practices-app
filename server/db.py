"""SQLite connection and schema helpers shared by API modules."""
from __future__ import annotations

import os
import sqlite3
import re
from urllib.parse import unquote, urlsplit
from threading import Lock
from pathlib import Path

_schema_lock = Lock()

ROOT = Path(__file__).resolve().parents[1]


def database_path() -> Path:
    return Path(os.environ.get("OPEN_PRACTICES_DB", ROOT / "data" / "open-practices.sqlite")).expanduser()


def get_db() -> sqlite3.Connection:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    with _schema_lock:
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
        CREATE TABLE IF NOT EXISTS profile_pictures (
            digest TEXT PRIMARY KEY,
            image BLOB NOT NULL
        );
        CREATE TABLE IF NOT EXISTS github_account_claims (
            profile_id TEXT PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
            github_user_id TEXT NOT NULL UNIQUE,
            github_login TEXT NOT NULL COLLATE NOCASE UNIQUE,
            verified_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS profile_group_members (
            profile_id TEXT PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
            primary_profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS inbox_seen (
            profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            event_key TEXT NOT NULL,
            stamp TEXT NOT NULL,
            PRIMARY KEY (event_key, profile_id, stamp)
        ) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS profile_identity_preferences (
            profile_id TEXT PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
            display_name TEXT,
            picture_url TEXT,
            custom_display_name INTEGER NOT NULL DEFAULT 0,
            custom_picture INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS profile_group_members_primary
            ON profile_group_members(primary_profile_id, profile_id);
        CREATE TABLE IF NOT EXISTS practices (
            id TEXT PRIMARY KEY,
            author_profile_id TEXT NOT NULL REFERENCES profiles(id),
            body TEXT NOT NULL,
            published_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            parent_practice_id TEXT REFERENCES practices(id),
            kind TEXT NOT NULL DEFAULT 'practice' CHECK (kind IN ('practice', 'question')),
            deleted_at TEXT
        );
        CREATE TABLE IF NOT EXISTS practice_replies (
            id TEXT PRIMARY KEY,
            practice_id TEXT NOT NULL REFERENCES practices(id),
            author_profile_id TEXT NOT NULL REFERENCES profiles(id),
            body TEXT NOT NULL,
            published_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            reply_to_id TEXT REFERENCES practice_replies(id) ON DELETE SET NULL,
            deleted_at TEXT
        );
        CREATE INDEX IF NOT EXISTS practice_replies_order
            ON practice_replies(practice_id, published_at, id);
        CREATE INDEX IF NOT EXISTS practices_feed_order
            ON practices(published_at DESC, id DESC);
        CREATE TABLE IF NOT EXISTS practice_accepted_answers (
            practice_id TEXT PRIMARY KEY REFERENCES practices(id) ON DELETE CASCADE,
            answer_kind TEXT NOT NULL CHECK (answer_kind IN ('comment', 'practice')),
            answer_id TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS semantic_embeddings (
            kind TEXT NOT NULL CHECK (kind IN ('practices', 'replies', 'listings')),
            item_id TEXT NOT NULL,
            model TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            embedding TEXT NOT NULL,
            PRIMARY KEY (kind, item_id, model)
        ) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS github_listings (
            id TEXT PRIMARY KEY,
            profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            category TEXT NOT NULL CHECK (category IN ('skill', 'bundle')),
            name TEXT NOT NULL,
            source_url TEXT NOT NULL,
            github_owner TEXT NOT NULL,
            github_repo TEXT NOT NULL,
            github_folder TEXT NOT NULL DEFAULT '',
            github_ref TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS github_listings_profile_category
            ON github_listings(profile_id, category, created_at DESC);
        CREATE TABLE IF NOT EXISTS practice_reactions (
            profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            target_type TEXT NOT NULL CHECK (target_type IN ('practice', 'reply')),
            target_id TEXT NOT NULL,
            reaction TEXT NOT NULL CHECK (reaction IN ('like', 'use')),
            created_at TEXT NOT NULL,
            PRIMARY KEY (profile_id, target_type, target_id, reaction)
        );
        CREATE INDEX IF NOT EXISTS practice_reactions_target
            ON practice_reactions(target_type, target_id, reaction, created_at);
        CREATE INDEX IF NOT EXISTS practice_reactions_profile_use
            ON practice_reactions(profile_id, reaction, created_at DESC);
        """
    )
    practice_columns = {row[1] for row in conn.execute("PRAGMA table_info(practices)")}
    if "kind" not in practice_columns:
        conn.execute("ALTER TABLE practices ADD COLUMN kind TEXT NOT NULL DEFAULT 'practice'")
    profile_columns = {row[1] for row in conn.execute("PRAGMA table_info(profiles)")}
    for name in ("display_name_custom", "picture_custom"):
        if name not in profile_columns:
            conn.execute(f"ALTER TABLE profiles ADD COLUMN {name} INTEGER NOT NULL DEFAULT 0")
    from server.bots import initialize_bot_schema, migrate_default_bot_names
    initialize_bot_schema(conn)
    migrate_default_bot_names(conn)
    # Existing installs get the relationship column without rebuilding the table.
    columns = {row[1] for row in conn.execute("PRAGMA table_info(practices)")}
    if "parent_practice_id" not in columns:
        conn.execute("ALTER TABLE practices ADD COLUMN parent_practice_id TEXT REFERENCES practices(id)")
    if "deleted_at" not in columns:
        conn.execute("ALTER TABLE practices ADD COLUMN deleted_at TEXT")
    for table in ("practices", "practice_replies"):
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, definition in (("author_actor_type", "TEXT NOT NULL DEFAULT 'human'"), ("author_bot_id", "TEXT"),
                                 ("editor_actor_type", "TEXT"), ("editor_bot_id", "TEXT"), ("editor_profile_id", "TEXT")):
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
    reply_columns = {row[1] for row in conn.execute("PRAGMA table_info(practice_replies)")}
    if "deleted_at" not in reply_columns:
        conn.execute("ALTER TABLE practice_replies ADD COLUMN deleted_at TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS practices_parent ON practices(parent_practice_id, published_at, id)")
    listing_columns = {row[1] for row in conn.execute("PRAGMA table_info(github_listings)")}
    if "github_ref" not in listing_columns:
        conn.execute("ALTER TABLE github_listings ADD COLUMN github_ref TEXT NOT NULL DEFAULT ''")
    if "actor_type" not in listing_columns:
        conn.execute("ALTER TABLE github_listings ADD COLUMN actor_type TEXT NOT NULL DEFAULT 'human'")
    if "actor_bot_id" not in listing_columns:
        conn.execute("ALTER TABLE github_listings ADD COLUMN actor_bot_id TEXT")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS git_sources (
            id TEXT PRIMARY KEY,
            profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            source_url TEXT NOT NULL,
            github_owner TEXT NOT NULL,
            github_repo TEXT NOT NULL,
            repo_id TEXT NOT NULL,
            branch TEXT NOT NULL,
            sha TEXT NOT NULL,
            last_sync TEXT,
            last_attempt TEXT,
            error TEXT,
            source_available INTEGER NOT NULL DEFAULT 1,
            auto_publish INTEGER NOT NULL DEFAULT 0,
            manifest_keys TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(profile_id, repo_id)
        );
        CREATE TABLE IF NOT EXISTS git_source_items (
            id TEXT PRIMARY KEY,
            source_id TEXT NOT NULL REFERENCES git_sources(id) ON DELETE CASCADE,
            item_key TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('skill','bundle')),
            path TEXT NOT NULL,
            artifact_id TEXT NOT NULL REFERENCES artifacts(id),
            UNIQUE(source_id, item_key),
            UNIQUE(artifact_id)
        );
        CREATE TABLE IF NOT EXISTS git_source_item_skills (
            item_id TEXT NOT NULL REFERENCES git_source_items(id) ON DELETE CASCADE,
            skill_key TEXT NOT NULL,
            position INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(item_id, skill_key)
        );
        CREATE TABLE IF NOT EXISTS artifacts (
            id TEXT PRIMARY KEY,
            profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            category TEXT NOT NULL CHECK (category IN ('skill', 'bundle')),
            title TEXT NOT NULL,
            slug TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            reader_description TEXT NOT NULL DEFAULT '',
            instructions TEXT NOT NULL DEFAULT '',
            source_url TEXT,
            github_owner TEXT,
            github_repo TEXT,
            github_folder TEXT NOT NULL DEFAULT '',
            github_ref TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            actor_type TEXT NOT NULL DEFAULT 'human',
            actor_bot_id TEXT,
            editor_actor_type TEXT,
            editor_bot_id TEXT,
            deleted_at TEXT,
            UNIQUE(profile_id, category, slug)
        );
        CREATE INDEX IF NOT EXISTS artifacts_collection_order
            ON artifacts(profile_id, category, created_at DESC, id);
        """
    )
    git_source_columns = {row[1] for row in conn.execute("PRAGMA table_info(git_sources)")}
    if "manifest_keys" not in git_source_columns:
        conn.execute("ALTER TABLE git_sources ADD COLUMN manifest_keys TEXT NOT NULL DEFAULT '[]'")
    if "last_attempt" not in git_source_columns:
        conn.execute("ALTER TABLE git_sources ADD COLUMN last_attempt TEXT")
    if "source_available" not in git_source_columns:
        conn.execute("ALTER TABLE git_sources ADD COLUMN source_available INTEGER NOT NULL DEFAULT 1")
    artifact_columns = {row[1] for row in conn.execute("PRAGMA table_info(artifacts)")}
    for table in ("practices", "artifacts"):
        if not any(row[1] == "agents" for row in conn.execute(f"PRAGMA table_info({table})")):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN agents TEXT NOT NULL DEFAULT '[]'")
    conn.execute("CREATE INDEX IF NOT EXISTS artifacts_feed_order ON artifacts(created_at DESC, id DESC) WHERE deleted_at IS NULL")
    if "reader_description" not in artifact_columns:
        conn.execute("ALTER TABLE artifacts ADD COLUMN reader_description TEXT NOT NULL DEFAULT ''")
    if "editor_profile_id" not in artifact_columns:
        conn.execute("ALTER TABLE artifacts ADD COLUMN editor_profile_id TEXT")
    # Removed artifacts retain their permanent UUID but release their readable
    # address. The marker cannot be produced by the title slugger.
    if conn.execute("SELECT 1 FROM artifacts WHERE deleted_at IS NOT NULL AND slug NOT LIKE '!deleted-%' LIMIT 1").fetchone():
        conn.execute("UPDATE artifacts SET slug='!deleted-' || id WHERE deleted_at IS NOT NULL AND slug NOT LIKE '!deleted-%'")
    practice_columns = {row[1] for row in conn.execute("PRAGMA table_info(practices)")}
    if "subject_artifact_id" not in practice_columns:
        conn.execute("ALTER TABLE practices ADD COLUMN subject_artifact_id TEXT REFERENCES artifacts(id)")
    conn.execute("CREATE INDEX IF NOT EXISTS practices_subject_order ON practices(subject_artifact_id, published_at DESC, id DESC)")
    conn.execute("""CREATE TABLE IF NOT EXISTS bundle_practices (
        bundle_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
        practice_id TEXT NOT NULL REFERENCES practices(id) ON DELETE CASCADE,
        position INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(bundle_id, practice_id)
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS bundle_practices_practice ON bundle_practices(practice_id, bundle_id)")
    _enable_artifact_discussion(conn)
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS forget_removed_inbox_reaction
        AFTER DELETE ON practice_reactions BEGIN
            DELETE FROM inbox_seen WHERE event_key =
                'reaction:' || OLD.target_type || ':' || OLD.target_id || ':' || OLD.profile_id || ':' || OLD.reaction;
        END
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS practices_author ON practices(author_profile_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS comments_author ON practice_replies(author_profile_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS comments_reply_to ON practice_replies(reply_to_id) WHERE reply_to_id IS NOT NULL")
    if "human_selected" not in {row[1] for row in conn.execute("PRAGMA table_info(practice_reactions)")}:
        conn.execute("ALTER TABLE practice_reactions ADD COLUMN human_selected INTEGER NOT NULL DEFAULT 1")
    _migrate_github_listings(conn)
    conn.commit()


def _enable_artifact_discussion(conn: sqlite3.Connection) -> None:
    """Extend both target constraints atomically, retaining IDs and nested comments."""
    if any(row[1] == "artifact_id" for row in conn.execute("PRAGMA table_info(practice_replies)")):
        return
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
        # Another process may have finished the migration while we waited.
        if any(row[1] == "artifact_id" for row in conn.execute("PRAGMA table_info(practice_replies)")):
            return
    conn.execute("""CREATE TABLE item_comments (
        id TEXT PRIMARY KEY, practice_id TEXT REFERENCES practices(id),
        artifact_id TEXT REFERENCES artifacts(id),
        author_profile_id TEXT NOT NULL REFERENCES profiles(id), body TEXT NOT NULL,
        published_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        reply_to_id TEXT REFERENCES item_comments(id) ON DELETE SET NULL,
        deleted_at TEXT, author_actor_type TEXT NOT NULL DEFAULT 'human', author_bot_id TEXT,
        editor_actor_type TEXT, editor_bot_id TEXT, editor_profile_id TEXT,
        CHECK ((practice_id IS NULL) != (artifact_id IS NULL)))""")
    columns = ("id,practice_id,author_profile_id,body,published_at,updated_at,reply_to_id,"
               "deleted_at,author_actor_type,author_bot_id,editor_actor_type,editor_bot_id,editor_profile_id")
    conn.execute(f"INSERT INTO item_comments ({columns}) SELECT {columns} FROM practice_replies")
    conn.execute("DROP TABLE practice_replies")
    conn.execute("ALTER TABLE item_comments RENAME TO practice_replies")
    for key, index in (("practice_id", "practice_replies_order"), ("artifact_id", "artifact_comments_order")):
        conn.execute(f"CREATE INDEX {index} ON practice_replies({key},published_at,id)")
    conn.execute("""CREATE TABLE item_reactions (
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        target_type TEXT NOT NULL CHECK (target_type IN ('practice','reply','artifact')),
        target_id TEXT NOT NULL, reaction TEXT NOT NULL CHECK (reaction IN ('like','use')),
        created_at TEXT NOT NULL, PRIMARY KEY (profile_id,target_type,target_id,reaction))""")
    conn.execute("INSERT INTO item_reactions SELECT profile_id,target_type,target_id,reaction,created_at FROM practice_reactions")
    conn.execute("DROP TABLE practice_reactions")
    conn.execute("ALTER TABLE item_reactions RENAME TO practice_reactions")
    conn.execute("CREATE INDEX practice_reactions_target ON practice_reactions(target_type,target_id,reaction,created_at)")
    conn.execute("CREATE INDEX practice_reactions_profile_use ON practice_reactions(profile_id,reaction,created_at DESC)")


def _artifact_slug(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug or "artifact"


def _migrate_github_listings(conn: sqlite3.Connection) -> None:
    """Copy existing listings once, retaining listing IDs as artifact permalinks."""
    rows = conn.execute(
        "SELECT * FROM github_listings ORDER BY profile_id, category, created_at, id"
    ).fetchall()
    for row in rows:
        if conn.execute("SELECT 1 FROM artifacts WHERE id = ?", (row["id"],)).fetchone():
            continue
        base = _artifact_slug(row["name"])
        slug = base
        suffix = 2
        while conn.execute(
            "SELECT 1 FROM artifacts WHERE profile_id = ? AND category = ? AND slug = ?",
            (row["profile_id"], row["category"], slug),
        ).fetchone():
            slug = f"{base}-{suffix}"
            suffix += 1
        columns = {item[1] for item in conn.execute("PRAGMA table_info(github_listings)")}
        ref = row["github_ref"] if "github_ref" in columns else ""
        if not ref:
            parts = [unquote(part) for part in urlsplit(row["source_url"]).path.split("/") if part]
            if len(parts) >= 4 and parts[2] == "tree":
                ref = parts[3]
        actor_type = row["actor_type"] if "actor_type" in columns else "human"
        actor_bot_id = row["actor_bot_id"] if "actor_bot_id" in columns else None
        conn.execute(
            """INSERT INTO artifacts(
                id, profile_id, category, title, slug, source_url, github_owner,
                github_repo, github_folder, github_ref, created_at, actor_type, actor_bot_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (row["id"], row["profile_id"], row["category"], row["name"], slug,
             row["source_url"], row["github_owner"], row["github_repo"],
             row["github_folder"], ref, row["created_at"], actor_type, actor_bot_id),
        )
