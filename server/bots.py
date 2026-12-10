"""Contributor bots and delegated, revocable bearer tokens."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import uuid
from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import unquote

TIERS = ("read-only", "read-write", "read-write-admin")
USER_SCOPES = ("own", "trusted", "all")
CONTENT_SCOPES = ("trusted", "trusted_and_used", "all")
DEFAULT_EXPIRY = timedelta(days=30)
MAX_TRUSTED_PROFILES = 500
BOT_SCHEMA = """
CREATE TABLE IF NOT EXISTS bots (
    id TEXT PRIMARY KEY,
    owner_profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    picture_url TEXT,
    is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
    created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS bots_one_default_per_owner
    ON bots(owner_profile_id) WHERE is_default = 1;
CREATE TABLE IF NOT EXISTS access_tokens (
    id TEXT PRIMARY KEY,
    owner_profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    bot_id TEXT NOT NULL REFERENCES bots(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    tier TEXT NOT NULL CHECK (tier IN ('read-only', 'read-write', 'read-write-admin')),
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    parent_token_id TEXT REFERENCES access_tokens(id),
    revoked_at TEXT,
    user_scope TEXT NOT NULL DEFAULT 'all' CHECK (user_scope IN ('own', 'trusted', 'all')),
    content_scope TEXT NOT NULL DEFAULT 'all' CHECK (content_scope IN ('all', 'trusted', 'trusted_and_used'))
);
CREATE INDEX IF NOT EXISTS access_tokens_owner ON access_tokens(owner_profile_id);
CREATE INDEX IF NOT EXISTS access_tokens_parent ON access_tokens(parent_token_id);
CREATE TABLE IF NOT EXISTS trusted_profiles (
    owner_profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    trusted_profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    PRIMARY KEY (owner_profile_id, trusted_profile_id),
    CHECK (owner_profile_id != trusted_profile_id)
);
CREATE INDEX IF NOT EXISTS trusted_profiles_lookup ON trusted_profiles(owner_profile_id, trusted_profile_id);
"""


def _now(now: datetime | None = None) -> datetime:
    value = now or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _dict(row, columns):
    if row is None:
        return None
    return dict(row) if isinstance(row, sqlite3.Row) else dict(zip(columns, row))


def initialize_bot_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(BOT_SCHEMA)
    columns = {row[1] for row in conn.execute("PRAGMA table_info(access_tokens)")}
    if "user_scope" not in columns:
        conn.execute("ALTER TABLE access_tokens ADD COLUMN user_scope TEXT NOT NULL DEFAULT 'all'")
    if "content_scope" not in columns:
        conn.execute("ALTER TABLE access_tokens ADD COLUMN content_scope TEXT NOT NULL DEFAULT 'all'")


def _default_bot_name(conn: sqlite3.Connection, profile_id: str) -> str:
    row = conn.execute("""
        SELECT CASE WHEN pref.custom_display_name THEN pref.display_name ELSE p.display_name END
        FROM profiles p LEFT JOIN profile_identity_preferences pref ON pref.profile_id = p.id
        WHERE p.id = ?
    """, (profile_id,)).fetchone()
    display_name = (row[0] if row else None) or "Contributor"
    return display_name[:74].rstrip() + "'s bot"


def migrate_default_bot_names(conn: sqlite3.Connection) -> None:
    """Replace the original generated name once, preserving later and custom names."""
    if conn.execute("PRAGMA user_version").fetchone()[0] >= 1:
        return
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("PRAGMA user_version").fetchone()[0] >= 1:
            return
    for bot_id, owner in conn.execute("SELECT id, owner_profile_id FROM bots WHERE is_default=1 AND name='Default bot'").fetchall():
        conn.execute("UPDATE bots SET name=? WHERE id=?", (_default_bot_name(conn, owner), bot_id))
    conn.execute("PRAGMA user_version = 1")


def ensure_default_bot(conn: sqlite3.Connection, profile_id: str) -> dict:
    row = conn.execute(
        "SELECT id, owner_profile_id, name, picture_url, is_default FROM bots "
        "WHERE owner_profile_id = ? AND is_default = 1", (profile_id,),
    ).fetchone()
    if row is None:
        bot_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO bots (id, owner_profile_id, name, is_default, created_at) VALUES (?, ?, ?, 1, ?) ON CONFLICT DO NOTHING",
            (bot_id, profile_id, _default_bot_name(conn, profile_id), _stamp(_now())),
        )
        row = conn.execute(
            "SELECT id, owner_profile_id, name, picture_url, is_default FROM bots WHERE owner_profile_id = ? AND is_default = 1", (profile_id,)
        ).fetchone()
    return _dict(row, ("id", "owner_profile_id", "name", "picture_url", "is_default"))


_BOT_SELECT = """SELECT b.id, b.owner_profile_id, b.name, b.picture_url, b.is_default,
                        p.display_name AS owner_name, p.picture_url AS owner_picture
                   FROM bots b JOIN profiles p ON p.id=b.owner_profile_id"""


def _bot_dto(row):
    return {"id": row["id"], "ownerProfileId": row["owner_profile_id"], "name": row["name"],
            "pictureUrl": row["picture_url"], "isDefault": bool(row["is_default"]),
            "owner": {"displayName": row["owner_name"], "pictureUrl": row["owner_picture"]}}


def _token_dto(row):
    return {"id": row["id"], "ownerProfileId": row["owner_profile_id"], "name": row["name"],
            "botId": row["bot_id"], "tier": row["tier"],
            "createdAt": row["created_at"], "expiresAt": row["expires_at"],
            "revoked": row["revoked_at"] is not None, "parentTokenId": row["parent_token_id"],
            "userScope": row["user_scope"], "contentScope": row["content_scope"]}


def trusted_profile_ids(conn: sqlite3.Connection, owner_profile_id: str) -> set[str]:
    return {row[0] for row in conn.execute(
        "SELECT trusted_profile_id FROM trusted_profiles WHERE owner_profile_id=?",
        (owner_profile_id,),
    )}


def can_read_profile(conn: sqlite3.Connection, actor: dict | None, profile_id: str) -> bool:
    if actor is None:
        return True
    owner_id = actor["owner_profile_id"]
    if profile_id == owner_id:
        return True
    if actor.get("user_scope", "all") == "all":
        return True
    if actor.get("user_scope", "all") == "own":
        return False
    return profile_id in trusted_profile_ids(conn, owner_id)


def can_read_author(conn: sqlite3.Connection, actor: dict | None, profile_id: str, *,
                    kind: str | None = None, item_id: str | None = None) -> bool:
    from server.token_scope import scope_allows
    if actor is None or actor["owner_profile_id"] == profile_id:
        return True
    if actor["user_scope"] == "all" and actor["content_scope"] == "all":
        return True
    owner_id = actor["owner_profile_id"]
    trusted = profile_id in trusted_profile_ids(conn, owner_id)
    target_type = "artifact" if kind == "listing" else kind
    used = False
    if not trusted and actor["content_scope"] == "trusted_and_used" and kind and item_id:
        used = conn.execute(
            "SELECT 1 FROM practice_reactions WHERE profile_id=? AND target_type=? AND target_id=? AND reaction='use' AND human_selected=1",
            (owner_id, target_type, item_id),
        ).fetchone() is not None
    return scope_allows(actor, profile_id, trusted, used)


def can_read_item(conn: sqlite3.Connection, actor: dict | None, kind: str, item_id: str) -> bool:
    """Apply both token scopes to a content row. The owner can always read own items."""
    if actor is None:
        return True
    tables = {
        "practice": ("practices", "author_profile_id", "id", "deleted_at"),
        "artifact": ("artifacts", "profile_id", "id", "deleted_at"),
        "reply": ("practice_replies", "author_profile_id", "id", "deleted_at"),
        "listing": ("github_listings", "profile_id", "id", None),
    }
    if kind not in tables:
        return False
    table, author_column, id_column, deleted_column = tables[kind]
    sql = f"SELECT {author_column} FROM {table} WHERE {id_column}=?"
    if deleted_column:
        sql += f" AND {deleted_column} IS NULL"
    row = conn.execute(sql, (item_id,)).fetchone()
    if row is None and kind == "listing":
        row = conn.execute("SELECT profile_id FROM artifacts WHERE id=? AND deleted_at IS NULL", (item_id,)).fetchone()
    if row is None:
        return False
    author_id = row[0]
    owner_id = actor["owner_profile_id"]
    return can_read_author(conn, actor, author_id, kind=kind, item_id=item_id)


def filter_items(conn: sqlite3.Connection, actor: dict | None, kind: str, items: list[dict]) -> list[dict]:
    if actor is None:
        return items
    return [item for item in items if can_read_item(conn, actor, kind, item["id"])]


def _expiry(value, now: datetime) -> datetime:
    if value is None or value == "":
        return now + DEFAULT_EXPIRY
    if not isinstance(value, str):
        raise ValueError("expiresAt must be an ISO date or timestamp.")
    try:
        if len(value) == 10:
            parsed = datetime.combine(date.fromisoformat(value), time.max, timezone.utc)
        else:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            parsed = parsed.astimezone(timezone.utc)
    except ValueError as exc:
        raise ValueError("expiresAt must be a valid ISO date or timestamp.") from exc
    if parsed <= now:
        raise ValueError("expiresAt must be in the future.")
    return parsed


def issue_token(conn: sqlite3.Connection, profile_id: str, data: dict, *, parent=None, now=None) -> tuple[dict, str]:
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")
    now = _now(now)
    name = data.get("name", "Access token")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
        raise ValueError("Token name must be between 1 and 80 characters.")
    tier = data.get("tier", "read-only")
    if not isinstance(tier, str) or tier not in TIERS:
        raise ValueError("tier must be one of read-only, read-write, or read-write-admin.")
    parent_id = parent["token_id"] if parent else None
    if parent and parent["tier"] != "read-write-admin":
        raise PermissionError("Only read-write-admin tokens can issue tokens.")
    if parent and parent.get("delegation_depth", 0) >= 63:
        raise ValueError("Delegation chains cannot be longer than 64 tokens.")
    default_user_scope = "own" if parent and parent.get("user_scope") == "own" else "trusted"
    default_content_scope = "trusted" if parent and parent.get("content_scope") == "trusted" else "trusted_and_used"
    user_scope = data.get("userScope", default_user_scope)
    content_scope = data.get("contentScope", default_content_scope)
    if user_scope not in USER_SCOPES or content_scope not in CONTENT_SCOPES:
        raise ValueError("Choose a valid user and content access scope.")
    if parent:
        if USER_SCOPES.index(user_scope) > USER_SCOPES.index(parent.get("user_scope", "all")):
            raise PermissionError("A delegated token cannot widen its issuer's user scope.")
        if CONTENT_SCOPES.index(content_scope) > CONTENT_SCOPES.index(parent.get("content_scope", "all")):
            raise PermissionError("A delegated token cannot widen its issuer's content scope.")
    expires = _expiry(data.get("expiresAt"), now)
    if parent:
        expires = min(expires, datetime.fromisoformat(parent["expires_at"].replace("Z", "+00:00")))
        if expires <= now:
            raise ValueError("expiresAt must be in the future and no later than the issuing token.")
    bot_id = data.get("botId") or ensure_default_bot(conn, profile_id)["id"]
    if not isinstance(bot_id, str):
        raise ValueError("Choose a bot owned by this profile.")
    bot = conn.execute("SELECT id FROM bots WHERE id = ? AND owner_profile_id = ?", (bot_id, profile_id)).fetchone()
    if bot is None:
        raise ValueError("Choose a bot owned by this profile.")
    secret = "op_" + secrets.token_urlsafe(32)
    token_id = str(uuid.uuid4())
    created, expiry = _stamp(now), _stamp(expires)
    conn.execute(
        "INSERT INTO access_tokens (id, owner_profile_id, bot_id, name, token_hash, tier, created_at, expires_at, parent_token_id, user_scope, content_scope) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (token_id, profile_id, bot_id, name.strip(), hashlib.sha256(secret.encode()).hexdigest(), tier, created, expiry, parent_id, user_scope, content_scope),
    )
    row = conn.execute("SELECT * FROM access_tokens WHERE id = ?", (token_id,)).fetchone()
    return _token_dto(row), secret


def resolve_token(conn: sqlite3.Connection, bearer: str, now: datetime | None = None) -> dict | None:
    """Resolve an opaque bearer token, preserving original owner and delegated ancestry."""
    if not isinstance(bearer, str) or not bearer:
        return None
    digest = hashlib.sha256(bearer.encode()).hexdigest()
    row = conn.execute(
        "SELECT t.id, t.owner_profile_id, t.bot_id, t.tier, t.expires_at, t.parent_token_id, t.revoked_at, t.user_scope, t.content_scope, "
        "b.name AS bot_name, b.picture_url AS bot_picture_url FROM access_tokens t "
        "JOIN bots b ON b.id = t.bot_id WHERE t.token_hash = ?", (digest,),
    ).fetchone()
    item = _dict(row, ("id", "owner_profile_id", "bot_id", "tier", "expires_at", "parent_token_id", "revoked_at", "user_scope", "content_scope", "bot_name", "bot_picture_url"))
    if item is None:
        return None
    current = _now(now)
    # Walk every ancestor so revoking an issuer invalidates all delegated descendants.
    cursor = item
    ancestors = set()
    effective_expiry = datetime.fromisoformat(item["expires_at"].replace("Z", "+00:00"))
    depth = 0
    while cursor:
        if cursor["id"] in ancestors or depth >= 64:
            return None
        ancestors.add(cursor["id"])
        expires = datetime.fromisoformat(cursor["expires_at"].replace("Z", "+00:00"))
        if cursor["revoked_at"] or expires <= current:
            return None
        effective_expiry = min(effective_expiry, expires)
        parent_id = cursor["parent_token_id"]
        cursor = None if not parent_id else _dict(conn.execute(
            "SELECT id, owner_profile_id, expires_at, parent_token_id, revoked_at, user_scope, content_scope FROM access_tokens WHERE id = ?", (parent_id,)
        ).fetchone(), ("id", "owner_profile_id", "expires_at", "parent_token_id", "revoked_at", "user_scope", "content_scope"))
        if cursor and (cursor["owner_profile_id"] != item["owner_profile_id"]):
            return None
        depth += 1
    return {
        "profile_id": item["owner_profile_id"], "owner_profile_id": item["owner_profile_id"],
        "bot_id": item["bot_id"], "bot_name": item["bot_name"], "bot_picture_url": item["bot_picture_url"],
        "tier": item["tier"], "token_id": item["id"], "parent_token_id": item["parent_token_id"],
        "user_scope": item["user_scope"], "content_scope": item["content_scope"],
        "expires_at": _stamp(effective_expiry), "delegation_depth": depth - 1, "actor_type": "bot",
    }


def _body(handler):
    from server.api import _body as read_body
    return read_body(handler)


def handle_routes(handler, conn: sqlite3.Connection, path: str, query) -> bool:
    """Handle private bot and token routes. Human OAuth owns these settings routes."""
    trusted_match = re.fullmatch(r"/api/profile/trusted-users(?:/([^/]+))?", path)
    if trusted_match:
        trusted_profile_id = unquote(trusted_match.group(1)) if trusted_match.group(1) else None
        if handler.headers.get("Authorization") is not None:
            handler.send_json(403, {"error": "Trust settings require the signed-in profile owner."})
            return True
        if handler.command not in ("GET", "HEAD", "POST", "DELETE"):
            handler.send_response(405); handler.send_header("Allow", "GET, HEAD, POST, DELETE"); handler.end_headers(); return True
        write = handler.command in ("POST", "DELETE")
        from server import google_login
        from server.api import _profile_for, _same_origin
        if write and not _same_origin(handler):
            handler.send_json(403, {"error": "Requests must come from this site."})
            return True
        subject = google_login.session_owner(handler)
        if subject is None:
            handler.send_json(401, {"error": "Sign in to manage trusted profiles."})
            return True
        if write:
            profile = _profile_for(handler, conn, write=True)
            if profile is None:
                handler.send_json(401, {"error": "Sign in to manage trusted profiles."})
                return True
        if not conn.in_transaction:
            conn.execute("BEGIN")
        original = conn.execute("SELECT id FROM profiles WHERE google_subject=?", (subject,)).fetchone()
        if original is None:
            if not write and not (query or {}).get("ownerProfileId"):
                handler.send_json(200, {"items": []})
            else:
                handler.send_json(404, {"error": "Profile not found."})
            return True
        from server.groups import member_ids
        original_id = original[0]
        members = set(member_ids(conn, original_id))
        owner_id = (query or {}).get("ownerProfileId", [original_id])[0]
        if not isinstance(owner_id, str) or owner_id not in members:
            handler.send_json(404, {"error": "Profile not found."})
            return True
        if handler.command in ("GET", "HEAD"):
            rows = conn.execute(
                "SELECT t.trusted_profile_id AS profileId, p.display_name AS displayName, p.picture_url AS pictureUrl "
                "FROM trusted_profiles t JOIN profiles p ON p.id=t.trusted_profile_id "
                "WHERE t.owner_profile_id=? ORDER BY p.display_name COLLATE NOCASE, p.id", (owner_id,)
            ).fetchall()
            handler.send_json(200, {"items": [dict(row) for row in rows]})
            return True
        try:
            if trusted_profile_id is None:
                raise ValueError("Choose a profile to trust.")
            if handler.command == "POST":
                if trusted_profile_id in members:
                    raise ValueError("Linked profiles are already part of your account.")
                if not conn.execute("SELECT 1 FROM profiles WHERE id=?", (trusted_profile_id,)).fetchone():
                    raise ValueError("A selected profile could not be found.")
                exists = conn.execute(
                    "SELECT 1 FROM trusted_profiles WHERE owner_profile_id=? AND trusted_profile_id=?",
                    (owner_id, trusted_profile_id),
                ).fetchone()
                if not exists:
                    count = conn.execute("SELECT COUNT(*) FROM trusted_profiles WHERE owner_profile_id=?", (owner_id,)).fetchone()[0]
                    if count >= MAX_TRUSTED_PROFILES:
                        raise ValueError("You can trust up to 500 profiles.")
                conn.execute("INSERT OR IGNORE INTO trusted_profiles(owner_profile_id,trusted_profile_id,created_at) VALUES(?,?,?)",
                             (owner_id, trusted_profile_id, _stamp(_now())))
            else:
                conn.execute("DELETE FROM trusted_profiles WHERE owner_profile_id=? AND trusted_profile_id=?",
                             (owner_id, trusted_profile_id))
            rows = conn.execute(
                "SELECT t.trusted_profile_id AS profileId, p.display_name AS displayName, p.picture_url AS pictureUrl "
                "FROM trusted_profiles t JOIN profiles p ON p.id=t.trusted_profile_id "
                "WHERE t.owner_profile_id=? ORDER BY p.display_name COLLATE NOCASE, p.id", (owner_id,)
            ).fetchall()
            conn.commit()
            handler.send_json(200, {"items": [dict(row) for row in rows]})
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            conn.rollback(); handler.send_json(400, {"error": str(exc)})
        return True
    if not (path == "/api/bots" or path.startswith("/api/bots/") or path == "/api/tokens" or path.startswith("/api/tokens/")):
        return False
    # Schema is initialized by get_db before request dispatch. executescript here
    # would implicitly commit an in-flight authorization transaction.
    from server.api import _bearer_actor, _method_not_allowed, _profile_for, _same_origin
    write_route = (handler.command == "POST" or handler.command == "PATCH" or handler.command == "DELETE")
    payload = None
    if handler.command in ("POST", "PATCH"):
        try:
            payload = _body(handler)
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            handler.send_json(400, {"error": str(exc)})
            return True
    if write_route and not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    has_authorization = handler.headers.get("Authorization") is not None
    actor = _bearer_actor(handler, conn) if has_authorization else None
    if actor is False:
        handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."})
        return True
    if actor:
        from server.profiles import get_profile
        profile = get_profile(conn, actor["profile_id"])
    else:
        profile = _profile_for(handler, conn, write=write_route)
    if profile is None:
        handler.send_json(401, {"error": "Sign in to manage bots and tokens."})
        return True
    profile_id = profile["id"]
    if actor:
        owner_profile_ids = [profile_id]
    else:
        try:
            from server.groups import member_ids
            owner_profile_ids = member_ids(conn, profile_id)
        except ImportError:
            # The groups module is introduced by the linked-profile ticket.
            owner_profile_ids = [profile_id]
    owner_marks = ",".join("?" for _ in owner_profile_ids)

    def require_admin():
        if actor and actor["tier"] != "read-write-admin":
            handler.send_json(403, {"error": "This operation requires a read-write-admin access token."})
            return False
        return True

    def require_origin_for_human():
        if actor is None and not _same_origin(handler):
            handler.send_json(403, {"error": "Requests must come from this site."})
            return False
        return True

    ensure_default_bot(conn, profile_id)
    # Keep profile/group authorization and the eventual mutation in one transaction.
    if not write_route:
        conn.commit()
    if path == "/api/bots":
        if handler.command in ("GET", "HEAD"):
            if not require_admin(): return True
            rows = conn.execute(_BOT_SELECT + f" WHERE owner_profile_id IN ({owner_marks}) ORDER BY (owner_profile_id = ?) DESC, is_default DESC, name COLLATE NOCASE", (*owner_profile_ids, profile_id)).fetchall()
            handler.send_json(200, {"items": [_bot_dto(row) for row in rows]})
            return True
        if handler.command == "POST":
            if not require_admin() or not require_origin_for_human(): return True
            try:
                data = payload
                name = data.get("name")
                if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
                    raise ValueError("Bot name must be between 1 and 80 characters.")
                picture = data.get("pictureUrl")
                if picture is not None and (not isinstance(picture, str) or len(picture) > 2048):
                    raise ValueError("pictureUrl must be text up to 2048 characters.")
                bot_id = str(uuid.uuid4())
                conn.execute("INSERT INTO bots (id, owner_profile_id, name, picture_url, is_default, created_at) VALUES (?, ?, ?, ?, 0, ?)", (bot_id, profile_id, name.strip(), picture or None, _stamp(_now())))
                conn.commit()
                row = conn.execute(_BOT_SELECT + " WHERE b.id = ?", (bot_id,)).fetchone()
                handler.send_json(201, _bot_dto(row))
            except (ValueError, PermissionError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                conn.rollback(); handler.send_json(400, {"error": str(exc)})
            return True
        _method_not_allowed(handler, "GET, HEAD, POST"); return True
    if path.startswith("/api/bots/"):
        bot_id = unquote(path[len("/api/bots/"):])
        if handler.command != "PATCH":
            _method_not_allowed(handler, "PATCH"); return True
        if not require_origin_for_human(): return True
        if actor:
            allowed = actor["tier"] == "read-write-admin" or (
                actor["tier"] == "read-write" and actor["bot_id"] == bot_id
            )
            if not allowed:
                handler.send_json(403, {"error": "This access token cannot edit that bot."}); return True
        try:
            changes = payload
            if not changes or any(k not in ("name", "pictureUrl") for k in changes): raise ValueError("Only name and pictureUrl can be changed.")
            assignments, values = [], []
            if "name" in changes:
                value = changes["name"]
                if not isinstance(value, str) or not value.strip() or len(value.strip()) > 80: raise ValueError("Bot name must be between 1 and 80 characters.")
                assignments.append("name = ?"); values.append(value.strip())
            if "pictureUrl" in changes:
                value = changes["pictureUrl"]
                if value is not None and (not isinstance(value, str) or len(value) > 2048): raise ValueError("pictureUrl must be text up to 2048 characters.")
                assignments.append("picture_url = ?"); values.append(value or None)
            owner = conn.execute("SELECT owner_profile_id FROM bots WHERE id = ?", (bot_id,)).fetchone()
            owner_id = owner[0] if owner else None
            if owner_id not in owner_profile_ids:
                handler.send_json(404, {"error": "Bot not found."}); return True
            values += [bot_id, owner_id]
            conn.execute(f"UPDATE bots SET {', '.join(assignments)} WHERE id = ? AND owner_profile_id = ?", values)
            row = conn.execute(_BOT_SELECT + " WHERE b.id = ? AND owner_profile_id = ?", (bot_id, owner_id)).fetchone()
            if row is None: handler.send_json(404, {"error": "Bot not found."})
            else:
                conn.commit(); handler.send_json(200, _bot_dto(row))
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            conn.rollback(); handler.send_json(400, {"error": str(exc)})
        return True
    if path == "/api/tokens":
        if handler.command in ("GET", "HEAD"):
            if not require_admin(): return True
            rows = conn.execute(f"SELECT * FROM access_tokens WHERE owner_profile_id IN ({owner_marks}) ORDER BY created_at DESC", owner_profile_ids).fetchall()
            handler.send_json(200, {"items": [_token_dto(row) for row in rows]}); return True
        if handler.command == "POST":
            if not require_admin() or not require_origin_for_human(): return True
            try:
                data = payload
                token_owner = profile_id
                if actor is None:
                    requested_bot_id = data.get("botId")
                    if requested_bot_id:
                        if not isinstance(requested_bot_id, str):
                            raise ValueError("Choose a bot owned by this profile group.")
                        owner = conn.execute("SELECT owner_profile_id FROM bots WHERE id = ?", (requested_bot_id,)).fetchone()
                        if owner is None or owner[0] not in owner_profile_ids:
                            raise ValueError("Choose a bot owned by this profile group.")
                        token_owner = owner[0]
                result, secret = issue_token(conn, token_owner, data, parent=actor if actor else None)
                conn.commit(); handler.send_json(201, {**result, "token": secret})
            except PermissionError as exc:
                conn.rollback(); handler.send_json(403, {"error": str(exc)})
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                conn.rollback(); handler.send_json(400, {"error": str(exc)})
            return True
        _method_not_allowed(handler, "GET, HEAD, POST"); return True
    if path.startswith("/api/tokens/"):
        token_id = unquote(path[len("/api/tokens/"):])
        if handler.command != "DELETE": _method_not_allowed(handler, "DELETE"); return True
        if not require_admin() or not require_origin_for_human(): return True
        owner = conn.execute("SELECT owner_profile_id FROM access_tokens WHERE id = ?", (token_id,)).fetchone()
        token_owner = owner[0] if owner else None
        if token_owner not in owner_profile_ids:
            handler.send_json(404, {"error": "Token not found."}); return True
        timestamp = _stamp(_now())
        cursor = conn.execute(
            "WITH RECURSIVE descendants(id) AS (SELECT id FROM access_tokens WHERE id = ? AND owner_profile_id = ? "
            "UNION ALL SELECT t.id FROM access_tokens t JOIN descendants d ON t.parent_token_id = d.id "
            "WHERE t.owner_profile_id = ?) "
            "UPDATE access_tokens SET revoked_at = COALESCE(revoked_at, ?) WHERE id IN (SELECT id FROM descendants)",
            (token_id, token_owner, token_owner, timestamp),
        )
        conn.commit()
        if cursor.rowcount == 0: handler.send_json(404, {"error": "Token not found."})
        else: handler.send_json(200, {"revoked": True})
        return True
    return False
