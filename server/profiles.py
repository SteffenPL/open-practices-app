"""Persistence helpers for stable public profile identities."""
from __future__ import annotations

import sqlite3
import uuid
from typing import Mapping


_PUBLIC_COLUMNS = "id, display_name, github_handle, picture_url"
_PATCH_COLUMNS = {
    "displayName": ("display_name", 80),
    "githubHandle": ("github_handle", 39),
    "pictureUrl": ("picture_url", 2048),
}


def get_profile(conn: sqlite3.Connection, profile_id: str) -> dict | None:
    """Return a profile's public identity fields, never its OAuth subject."""
    row = conn.execute(
        f"SELECT {_PUBLIC_COLUMNS} FROM profiles WHERE id = ?", (profile_id,)
    ).fetchone()
    if row is None:
        return None
    if isinstance(row, sqlite3.Row):
        return dict(row)
    return dict(zip(("id", "display_name", "github_handle", "picture_url"), row))


def ensure_profile(conn: sqlite3.Connection, google_subject: str) -> dict:
    """Create or retrieve the stable profile associated with one login subject."""
    if not isinstance(google_subject, str) or not google_subject:
        raise ValueError("A Google subject is required")
    conn.execute(
        "INSERT INTO profiles (id, google_subject) VALUES (?, ?) "
        "ON CONFLICT (google_subject) DO NOTHING",
        (str(uuid.uuid4()), google_subject),
    )
    profile = conn.execute(
        f"SELECT {_PUBLIC_COLUMNS} FROM profiles WHERE google_subject = ?",
        (google_subject,),
    ).fetchone()
    if profile is None:
        raise RuntimeError("Profile could not be loaded after creation")
    if isinstance(profile, sqlite3.Row):
        return dict(profile)
    return dict(zip(("id", "display_name", "github_handle", "picture_url"), profile))


def update_profile(conn: sqlite3.Connection, profile_id: str, changes: Mapping[str, object]) -> dict | None:
    """Update only editable public identity fields and return the saved profile."""
    if not isinstance(changes, Mapping) or not changes:
        raise ValueError("At least one profile field is required")
    if any(key not in _PATCH_COLUMNS for key in changes):
        raise ValueError("Unsupported profile field")

    assignments = []
    values = []
    for key, value in changes.items():
        column, limit = _PATCH_COLUMNS[key]
        if value is None and key != "displayName":
            normalized = None
        elif not isinstance(value, str):
            raise ValueError(f"{key} must be text")
        else:
            normalized = value.strip()
            if key == "githubHandle":
                normalized = normalized.removeprefix("@").strip()
            if len(normalized) > limit:
                raise ValueError(f"{key} is too long")
            if key == "displayName" and not normalized:
                raise ValueError("displayName cannot be empty")
            if key == "pictureUrl" and normalized == "":
                normalized = None
            if key == "githubHandle" and normalized == "":
                normalized = None
        assignments.append(f"{column} = ?")
        values.append(normalized)
    values.append(profile_id)
    cursor = conn.execute(
        f"UPDATE profiles SET {', '.join(assignments)} WHERE id = ?", values
    )
    if cursor.rowcount == 0:
        return None
    return get_profile(conn, profile_id)


def list_profile_practices(conn: sqlite3.Connection, profile_id: str) -> list[dict]:
    """List Practices published by any linked original profile, newest first."""
    from server.practices import _practice_dto, _attribution_select, _attribution_joins
    from server.groups import member_ids
    members = member_ids(conn, profile_id)
    marks = ",".join("?" for _ in members)
    rows = conn.execute(
        f"""SELECT p.*, a.id AS author_id, a.display_name, a.picture_url, {_attribution_select('p', 'a')}
           FROM practices p JOIN profiles a ON a.id=p.author_profile_id {_attribution_joins('p')}
           WHERE p.author_profile_id IN ({marks}) AND p.deleted_at IS NULL ORDER BY p.published_at DESC, p.id DESC""",
        members,
    ).fetchall()
    return [_practice_dto(row) for row in rows]


def list_profile_activity(conn: sqlite3.Connection, profile_id: str, viewer_id: str | None = None) -> list[dict]:
    """Build chronological public activity from every original profile in a group."""
    from server.practices import _practice_dto, _reply_dto, _attribution_select, _attribution_joins
    from server.reactions import decorate_practices
    from server.groups import member_ids
    members = member_ids(conn, profile_id)
    marks = ",".join("?" for _ in members)
    result: list[dict] = []
    practices = conn.execute(
        f"""SELECT p.*, a.id AS author_id, a.display_name, a.picture_url, {_attribution_select('p', 'a')}
           FROM practices p JOIN profiles a ON a.id=p.author_profile_id {_attribution_joins('p')}
           WHERE p.author_profile_id IN ({marks}) AND p.deleted_at IS NULL ORDER BY p.published_at DESC, p.id DESC""",
        members,
    ).fetchall()
    published = [_practice_dto(row) for row in practices]
    decorate_practices(conn, published, viewer_id)
    result.extend({"type": "practice", "at": item["published_at"], "item": item} for item in published)

    replies = conn.execute(
        f"""SELECT r.*, a.id AS author_id, a.display_name, a.picture_url, {_attribution_select('r', 'a')}
           FROM practice_replies r JOIN profiles a ON a.id=r.author_profile_id {_attribution_joins('r')}
           JOIN practices parent ON parent.id=r.practice_id
           WHERE r.author_profile_id IN ({marks}) AND r.deleted_at IS NULL AND parent.deleted_at IS NULL ORDER BY r.published_at DESC, r.id DESC""",
        members,
    ).fetchall()
    result.extend({"type": "reply", "at": row["published_at"], "item": _reply_dto(row)} for row in replies)

    from server.listings import list_profile_listings
    for listing in list_profile_listings(conn, profile_id):
        result.append({"type": "listing", "at": listing["createdAt"], "item": listing})

    from server.reactions import list_used
    for item in list_used(conn, profile_id, viewer_id):
        result.append({"type": "use", "at": item["used_at"], "item": item})

    result.sort(key=lambda activity: (activity["at"].replace(" ", "T"), activity["item"]["id"]), reverse=True)
    return result
