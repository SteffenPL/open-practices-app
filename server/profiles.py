"""Persistence helpers for stable public profile identities."""
from __future__ import annotations

import sqlite3
import uuid
from typing import Mapping


_PUBLIC_COLUMNS = "id, display_name, github_handle, picture_url"
_PATCH_COLUMNS = {
    "displayName": ("display_name", 80),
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


def verified_github_login(conn: sqlite3.Connection, profile_id: str) -> str | None:
    """Return a public GitHub login only while its OAuth claim is active."""
    row = conn.execute("SELECT github_login FROM github_account_claims WHERE profile_id=?", (profile_id,)).fetchone()
    return row[0] if row else None


def search_public_profiles(conn: sqlite3.Connection, term: str) -> list[dict]:
    """Find a mention destination by its visible name or verified GitHub login."""
    query = term.strip().removeprefix("@")
    if not query or len(query) > 80:
        return []
    conn.create_function("casefold", 1, lambda value: value.casefold() if value else "", deterministic=True)
    rows = conn.execute("""
        WITH visible AS (
            SELECT p.id, gc.github_login,
                   CASE WHEN pref.custom_display_name THEN pref.display_name
                        ELSE p.display_name END AS display_name
            FROM profiles p
            LEFT JOIN profile_group_members m ON m.profile_id = p.id
            LEFT JOIN profile_identity_preferences pref ON pref.profile_id = p.id
            LEFT JOIN github_account_claims gc ON gc.profile_id = p.id
            WHERE m.primary_profile_id IS NULL OR m.primary_profile_id = p.id
        )
        SELECT id, COALESCE(NULLIF(display_name, ''), github_login) AS display_name
        FROM visible
        WHERE instr(casefold(display_name), ?) > 0
           OR instr(casefold(github_login), ?) > 0
        ORDER BY display_name COLLATE NOCASE, id LIMIT 10
    """, (query.casefold(), query.casefold()))
    return [{"id": row[0], "display_name": row[1]} for row in rows]


def ensure_profile(conn: sqlite3.Connection, google_subject: str, display_name: str | None = None,
                   picture_url: str | None = None) -> dict:
    """Create or retrieve the stable profile associated with one login subject."""
    if not isinstance(google_subject, str) or not google_subject:
        raise ValueError("A Google subject is required")
    conn.execute(
        "INSERT INTO profiles (id, google_subject) VALUES (?, ?) "
        "ON CONFLICT (google_subject) DO NOTHING",
        (str(uuid.uuid4()), google_subject),
    )
    if display_name or picture_url:
        has_picture_preference = any(column[1] == "picture_custom" for column in conn.execute("PRAGMA table_info(profiles)"))
        picture_default = "CASE WHEN picture_custom THEN picture_url ELSE COALESCE(picture_url, ?) END" if has_picture_preference else "COALESCE(picture_url, ?)"
        conn.execute(
            f"UPDATE profiles SET display_name=COALESCE(display_name, ?), picture_url={picture_default} "
            "WHERE google_subject=?", (display_name or None, picture_url or None, google_subject)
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


def get_group_profile(conn: sqlite3.Connection, profile_id: str) -> dict | None:
    """Return the chosen identity for the profile's current merged view."""
    from server.groups import member_ids, primary_id
    primary = primary_id(conn, profile_id)
    profile = get_profile(conn, primary)
    if profile is None:
        return None
    row = conn.execute(
        "SELECT display_name, picture_url, custom_display_name, custom_picture FROM profile_identity_preferences WHERE profile_id=?", (primary,)
    ).fetchone()
    if row:
        if row[2]:
            profile["display_name"] = row[0]
        if row[3]:
            profile["picture_url"] = row[1]
    return profile


def update_profile(conn: sqlite3.Connection, profile_id: str, changes: Mapping[str, object], *, merged_view=True) -> dict | None:
    """Update only editable public identity fields and return the saved profile."""
    if not isinstance(changes, Mapping) or not changes:
        raise ValueError("At least one profile field is required")
    if any(key not in _PATCH_COLUMNS for key in changes):
        raise ValueError("Unsupported profile field")

    grouped_primary = False
    group_members_now = []
    if merged_view and conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='profile_identity_preferences'").fetchone():
        from server.groups import member_ids, primary_id
        group_members_now = member_ids(conn, profile_id)
        grouped_primary = len(group_members_now) > 1 and primary_id(conn, profile_id) == profile_id
    previous_picture = None
    if "pictureUrl" in changes:
        previous = get_group_profile(conn, profile_id) if grouped_primary else get_profile(conn, profile_id)
        previous_picture = previous["picture_url"] if previous else None
    assignments = []
    values = []
    normalized_changes = {}
    for key, value in changes.items():
        column, limit = _PATCH_COLUMNS[key]
        if value is None and key != "displayName":
            normalized = None
        elif not isinstance(value, str):
            raise ValueError(f"{key} must be text")
        else:
            normalized = value.strip()
            if key == "pictureUrl" and normalized.startswith("data:"):
                from server.profile_pictures import store_picture
                normalized = store_picture(conn, normalized)
            if len(normalized) > limit:
                raise ValueError(f"{key} is too long")
            if key == "displayName" and not normalized:
                raise ValueError("displayName cannot be empty")
            if key == "pictureUrl" and normalized == "":
                normalized = None
        normalized_changes[key] = normalized
        if grouped_primary and key in ("displayName", "pictureUrl"):
            continue
        assignments.append(f"{column} = ?")
        values.append(normalized)
    if assignments:
        values.append(profile_id)
        cursor = conn.execute(f"UPDATE profiles SET {', '.join(assignments)} WHERE id = ?", values)
        if not cursor.rowcount:
            return None
    elif get_profile(conn, profile_id) is None:
        return None
    columns = {row[1] for row in conn.execute("PRAGMA table_info(profiles)")}
    if "displayName" in changes and "display_name_custom" in columns and not grouped_primary:
        conn.execute("UPDATE profiles SET display_name_custom=1 WHERE id=?", (profile_id,))
    if "pictureUrl" in changes and "picture_custom" in columns and not grouped_primary:
        conn.execute("UPDATE profiles SET picture_custom=1 WHERE id=?", (profile_id,))
    if grouped_primary:
        preference = conn.execute(
            "SELECT display_name, picture_url, custom_display_name, custom_picture FROM profile_identity_preferences WHERE profile_id=?",
            (profile_id,),
        ).fetchone()
        if preference is None:
            preference = conn.execute(
                "SELECT display_name, picture_url, display_name_custom, picture_custom FROM profiles WHERE id=?",
                (profile_id,),
            ).fetchone()
        chosen_name = normalized_changes.get("displayName", preference[0])
        chosen_picture = normalized_changes.get("pictureUrl", preference[1])
        custom_name = int("displayName" in normalized_changes) or preference[2]
        custom_picture = int("pictureUrl" in normalized_changes) or preference[3]
        for member in group_members_now:
            conn.execute(
                "INSERT INTO profile_identity_preferences(profile_id, display_name, picture_url, custom_display_name, custom_picture) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT(profile_id) DO UPDATE SET display_name=excluded.display_name, "
                "picture_url=excluded.picture_url, custom_display_name=excluded.custom_display_name, custom_picture=excluded.custom_picture",
                (member, chosen_name, chosen_picture, custom_name, custom_picture),
            )
    if previous_picture and previous_picture != normalized_changes.get("pictureUrl"):
        from server.profile_pictures import PICTURE_PATH
        old = PICTURE_PATH.fullmatch(previous_picture)
        if old:
            conn.execute(
                "DELETE FROM profile_pictures WHERE digest=? "
                "AND NOT EXISTS (SELECT 1 FROM profiles WHERE picture_url=?) "
                "AND NOT EXISTS (SELECT 1 FROM profile_identity_preferences WHERE picture_url=?) "
                "AND NOT EXISTS (SELECT 1 FROM bots WHERE picture_url=?)",
                (old[1], previous_picture, previous_picture, previous_picture),
            )
    return get_group_profile(conn, profile_id) if grouped_primary else get_profile(conn, profile_id)


def list_profile_practices(conn: sqlite3.Connection, profile_id: str) -> list[dict]:
    """List Practices published by any linked original profile, newest first."""
    from server.practices import practices_with_bundle_links, _accepted_answer_select, _attribution_select, _attribution_joins
    from server.groups import member_ids
    members = member_ids(conn, profile_id)
    marks = ",".join("?" for _ in members)
    rows = conn.execute(
        f"""SELECT p.*, a.id AS author_id, a.display_name, a.picture_url, subj.title AS subject_title, subj.deleted_at AS subject_deleted_at, subj.category AS subject_category,
                  (SELECT COUNT(*) FROM practice_replies r WHERE r.practice_id=p.id) AS reply_count, {_accepted_answer_select()}, {_attribution_select('p', 'a')}
           FROM practices p JOIN profiles a ON a.id=p.author_profile_id LEFT JOIN artifacts subj ON subj.id=p.subject_artifact_id {_attribution_joins('p')}
           WHERE p.author_profile_id IN ({marks}) AND p.deleted_at IS NULL ORDER BY p.published_at DESC, p.id DESC""",
        members,
    ).fetchall()
    return practices_with_bundle_links(conn, rows)


def list_profile_activity(conn: sqlite3.Connection, profile_id: str, viewer_id: str | None = None, *, viewer_grouped: bool = True) -> list[dict]:
    """Build chronological public activity from every original profile in a group."""
    from server.reactions import decorate_practices
    published = list_profile_practices(conn, profile_id)
    decorate_practices(conn, published, viewer_id, viewer_grouped=viewer_grouped)
    result = [{"type": "practice", "at": item["published_at"], "item": item} for item in published]

    from server.artifacts import read_artifacts
    from server.groups import member_ids
    members = member_ids(conn, profile_id)
    marks = ",".join("?" for _ in members)
    for item in read_artifacts(conn, f"a.profile_id IN ({marks}) AND a.deleted_at IS NULL", members, viewer_id, viewer_grouped=viewer_grouped):
        result.append({"type": "listing", "at": item["createdAt"], "item": item})

    from server.reactions import list_used
    for item in list_used(conn, profile_id, viewer_id, viewer_grouped=viewer_grouped):
        result.append({"type": "use", "at": item["used_at"], "item": item})

    result.sort(key=lambda activity: (activity["at"].replace(" ", "T"), activity["item"]["id"]), reverse=True)
    return result
