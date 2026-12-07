"""Human profile groups and reversible account linking."""
from __future__ import annotations

import sqlite3
import re


def primary_id(conn: sqlite3.Connection, profile_id: str) -> str:
    row = conn.execute("SELECT primary_profile_id FROM profile_group_members WHERE profile_id=?", (profile_id,)).fetchone()
    return row[0] if row else profile_id


def member_ids(conn: sqlite3.Connection, profile_id: str) -> list[str]:
    """Return the linked human identities for a profile, including itself."""
    primary = primary_id(conn, profile_id)
    rows = conn.execute("SELECT profile_id FROM profile_group_members WHERE primary_profile_id=? ORDER BY profile_id", (primary,)).fetchall()
    return sorted({profile_id, *(row[0] for row in rows)})


def group_members(conn: sqlite3.Connection, profile_id: str) -> list[dict]:
    ids = member_ids(conn, profile_id)
    if not ids:
        return []
    marks = ",".join("?" for _ in ids)
    rows = conn.execute(f"SELECT id, display_name, picture_url FROM profiles WHERE id IN ({marks})", ids).fetchall()
    primary = primary_id(conn, profile_id)
    members = [{"id": row[0], "displayName": row[1], "pictureUrl": row[2], "primary": row[0] == primary} for row in rows]
    return sorted(members, key=lambda member: (not member["primary"], member["id"]))


def link_profiles(conn: sqlite3.Connection, first_id: str, second_id: str) -> str:
    """Combine two disjoint groups. The first profile's primary remains primary."""
    first_primary, second_primary = primary_id(conn, first_id), primary_id(conn, second_id)
    if first_primary == second_primary:
        raise ValueError("These profiles are already linked.")
    first_members = member_ids(conn, first_id)
    second_members = member_ids(conn, second_id)
    for member_id in first_members + second_members:
        conn.execute("INSERT INTO profile_group_members(profile_id, primary_profile_id) VALUES (?, ?) "
                     "ON CONFLICT(profile_id) DO UPDATE SET primary_profile_id=excluded.primary_profile_id",
                     (member_id, first_primary))
    return first_primary


def choose_primary(conn: sqlite3.Connection, profile_id: str, new_primary_id: str) -> list[str]:
    members = member_ids(conn, profile_id)
    if new_primary_id not in members:
        raise ValueError("The selected profile is not linked to this account.")
    for member_id in members:
        conn.execute("INSERT INTO profile_group_members(profile_id, primary_profile_id) VALUES (?, ?) "
                     "ON CONFLICT(profile_id) DO UPDATE SET primary_profile_id=excluded.primary_profile_id",
                     (member_id, new_primary_id))
    return members


def unlink_profile(conn: sqlite3.Connection, profile_id: str, remove_id: str) -> list[str]:
    members = member_ids(conn, profile_id)
    if remove_id not in members:
        raise ValueError("The selected profile is not linked to this account.")
    if len(members) < 2:
        raise ValueError("At least one other linked profile is required.")
    remaining = [member_id for member_id in members if member_id != remove_id]
    primary = primary_id(conn, profile_id)
    if remove_id == primary:
        primary = remaining[0]
    conn.execute("DELETE FROM profile_group_members WHERE profile_id=?", (remove_id,))
    for member_id in remaining:
        conn.execute("INSERT INTO profile_group_members(profile_id, primary_profile_id) VALUES (?, ?) "
                     "ON CONFLICT(profile_id) DO UPDATE SET primary_profile_id=excluded.primary_profile_id",
                     (member_id, primary))
    return remaining


def handle_routes(handler, conn: sqlite3.Connection, path: str, query: dict) -> bool:
    if path not in ("/api/profile/groups", "/api/profile/groups/primary") and not re.fullmatch(r"/api/profile/groups/[0-9a-fA-F-]{36}", path):
        return False
    from server.api import _body, _same_origin
    from server.google_login import session_owner
    from server.profiles import ensure_profile, get_profile
    subject = session_owner(handler)
    if not subject:
        handler.send_json(401, {"error": "Sign in to manage linked profiles."})
        return True
    profile = ensure_profile(conn, subject)
    current_id = profile["id"]
    conn.commit()
    if path == "/api/profile/groups" and handler.command in ("GET", "HEAD"):
        handler.send_json(200, {"primaryId": primary_id(conn, current_id), "members": group_members(conn, current_id)})
        return True
    if handler.command not in ("POST", "DELETE"):
        handler.send_response(405)
        handler.send_header("Allow", "GET, HEAD, POST, DELETE")
        handler.end_headers()
        return True
    if not _same_origin(handler):
        handler.send_json(403, {"error": "Requests must come from this site."})
        return True
    try:
        if path == "/api/profile/groups/primary" and handler.command == "POST":
            data = _body(handler)
            new_id = data.get("primaryId")
            if not isinstance(new_id, str):
                raise ValueError("Choose a linked profile as primary.")
            choose_primary(conn, current_id, new_id)
        elif path.startswith("/api/profile/groups/") and handler.command == "DELETE":
            remove_id = path.rsplit("/", 1)[-1]
            unlink_profile(conn, current_id, remove_id)
        else:
            handler.send_response(405)
            handler.send_header("Allow", "POST" if path.endswith("/primary") else "DELETE")
            handler.end_headers()
            return True
    except (ValueError, UnicodeDecodeError) as exc:
        conn.rollback()
        handler.send_json(400, {"error": str(exc)})
        return True
    conn.commit()
    primary = primary_id(conn, current_id)
    primary_profile = get_profile(conn, primary)
    handler.send_json(200, {"primaryId": primary, "profile": {
        "id": primary_profile["id"], "displayName": primary_profile["display_name"],
        "pictureUrl": primary_profile["picture_url"], "githubHandle": primary_profile["github_handle"],
    }, "members": group_members(conn, current_id)})
    return True
