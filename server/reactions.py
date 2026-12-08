"""Durable, reversible reactions to Practices and discussion replies."""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone

_ID = re.compile(r"^[0-9a-fA-F-]{36}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _is_deleted(conn: sqlite3.Connection, target_type: str, target_id: str) -> bool:
    table = {"practice": "practices", "artifact": "artifacts", "reply": "practice_replies"}[target_type]
    columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    if "deleted_at" not in columns:
        return conn.execute(f"SELECT 1 FROM {table} WHERE id=?", (target_id,)).fetchone() is None
    row = conn.execute(f"SELECT deleted_at FROM {table} WHERE id=?", (target_id,)).fetchone()
    return row is None or row["deleted_at"] is not None


def _viewer_members(conn: sqlite3.Connection, viewer_id: str | None, grouped: bool) -> set[str]:
    from server.groups import member_ids
    return set(member_ids(conn, viewer_id) if grouped else [viewer_id]) if viewer_id else set()


def decorate_items(conn: sqlite3.Connection, items: list[dict], target_type: str, viewer_id: str | None = None, *, viewer_grouped: bool = True) -> list[dict]:
    from server.groups import primary_id
    viewer_members = _viewer_members(conn, viewer_id, viewer_grouped)
    for item in items:
        if _is_deleted(conn, target_type, item["id"]):
            item["like_count"] = 0; item["liked_by_me"] = False
            item["use_count"] = 0; item["used_by_me"] = False; item["used_at"] = None
            continue
        rows = conn.execute(
            "SELECT reaction, profile_id, created_at FROM practice_reactions WHERE target_type=? AND target_id=?",
            (target_type, item["id"]),
        ).fetchall()
        likes = [row for row in rows if row["reaction"] == "like"]
        uses = [row for row in rows if row["reaction"] == "use"]
        item["like_count"] = len({primary_id(conn, row["profile_id"]) for row in likes})
        item["liked_by_me"] = bool(viewer_members and any(row["profile_id"] in viewer_members for row in likes))
        mine = next((row for row in uses if row["profile_id"] in viewer_members), None)
        item["use_count"] = len({primary_id(conn, row["profile_id"]) for row in uses})
        item["used_by_me"] = mine is not None
        item["used_at"] = mine["created_at"] if mine else None
    return items


def decorate_practices(conn, items, viewer_id=None, *, viewer_grouped=True):
    return decorate_items(conn, items, "practice", viewer_id, viewer_grouped=viewer_grouped)


def decorate_replies(conn: sqlite3.Connection, items: list[dict], viewer_id: str | None = None, *, viewer_grouped: bool = True) -> list[dict]:
    from server.groups import primary_id
    viewer_members = _viewer_members(conn, viewer_id, viewer_grouped)
    for item in items:
        if _is_deleted(conn, "reply", item["id"]):
            item["like_count"] = 0; item["liked_by_me"] = False
            continue
        rows = conn.execute(
            "SELECT profile_id FROM practice_reactions WHERE target_type='reply' AND target_id=? AND reaction='like'",
            (item["id"],),
        ).fetchall()
        item["like_count"] = len({primary_id(conn, row["profile_id"]) for row in rows})
        item["liked_by_me"] = bool(viewer_members and any(row["profile_id"] in viewer_members for row in rows))
    return items


def set_reaction(conn: sqlite3.Connection, profile_id: str, target_type: str, target_id: str, reaction: str, active: bool, grouped: bool = True, *, human: bool = True) -> dict:
    from server.groups import member_ids, primary_id
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    members = member_ids(conn, profile_id) if grouped else [profile_id]
    marks = ",".join("?" for _ in members)
    selector = f"profile_id IN ({marks}) AND target_type=? AND target_id=? AND reaction=?"
    params = (*members, target_type, target_id, reaction)
    if active:
        owner = primary_id(conn, profile_id) if grouped else profile_id
        conn.execute(
            f"INSERT INTO practice_reactions(profile_id,target_type,target_id,reaction,created_at,human_selected) "
            f"SELECT ?,?,?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM practice_reactions WHERE {selector})",
            (owner, target_type, target_id, reaction, _now(), int(human), *params),
        )
        if human and reaction == "use":
            conn.execute("UPDATE practice_reactions SET human_selected=1 WHERE profile_id=? AND target_type=? AND target_id=? AND reaction='use'",
                         (owner, target_type, target_id))
    else:
        conn.execute(f"DELETE FROM practice_reactions WHERE {selector}", params)
    row = conn.execute(f"SELECT created_at FROM practice_reactions WHERE {selector} ORDER BY created_at DESC LIMIT 1", params).fetchone()
    rows = conn.execute(
        "SELECT profile_id FROM practice_reactions WHERE target_type=? AND target_id=? AND reaction=?",
        (target_type, target_id, reaction),
    ).fetchall()
    count = len({primary_id(conn, reaction_row["profile_id"]) for reaction_row in rows})
    return {"active": row is not None, "count": count, "created_at": row["created_at"] if row else None}


def list_used(conn: sqlite3.Connection, profile_id: str, viewer_id: str | None = None, *, viewer_grouped: bool = True) -> list[dict]:
    from server.practices import get_practice
    from server.groups import member_ids
    members = member_ids(conn, profile_id)
    marks = ",".join("?" for _ in members)
    rows = conn.execute(
        f"SELECT target_id, target_type, MIN(created_at) AS created_at FROM practice_reactions WHERE profile_id IN ({marks}) AND reaction='use' GROUP BY target_id, target_type ORDER BY created_at DESC, target_id",
        members,
    ).fetchall()
    from server.artifacts import read_artifacts
    result = []
    for row in rows:
        if row["target_type"] == "artifact":
            items = read_artifacts(conn, "a.id=? AND a.deleted_at IS NULL", (row["target_id"],), viewer_id, viewer_grouped=viewer_grouped)
            item = items[0] if items else None
        else:
            item = get_practice(conn, row["target_id"])
            if item and not item["deleted"]:
                decorate_practices(conn, [item], viewer_id, viewer_grouped=viewer_grouped)
            else:
                continue
        if item:
            item["used_at"] = row["created_at"]
            result.append(item)
    return result


def viewer_permissions(handler, conn, viewer, grouped, owner):
    from server.api import _bearer_actor
    from server.groups import member_ids
    actor = _bearer_actor(handler, conn)
    writable = bool(viewer) and (not actor or actor["tier"] != "read-only")
    owners = member_ids(conn, viewer) if viewer and grouped else [viewer]
    return {"viewer_can_edit": writable and owner in owners, "viewer_can_react": writable}


def _send_item_actions(handler, conn, collection, item_id):
    from server.api import _viewer_scope
    table, owner_column, kind = (("artifacts", "profile_id", "artifact") if collection == "artifacts"
                                 else ("practices", "author_profile_id", "practice"))
    extra = ", published_at" if kind == "practice" else ""
    row = conn.execute(f"SELECT {owner_column}{extra} FROM {table} WHERE id=? AND deleted_at IS NULL", (item_id,)).fetchone()
    if row is None:
        handler.send_json(404, {"error": "Item not found."})
        return
    viewer, grouped = _viewer_scope(handler, conn)
    item = {"id": item_id, **viewer_permissions(handler, conn, viewer, grouped, row[0])}
    item["viewer_can_delete"] = item["viewer_can_edit"]
    if kind == "practice":
        from server.practices import edit_deadline
        deadline = edit_deadline(row["published_at"])
        item["edit_until"] = deadline
        item["viewer_can_edit"] = bool(item["viewer_can_delete"] and deadline and datetime.now(timezone.utc) < datetime.fromisoformat(deadline))
    decorate_items(conn, [item], kind, viewer, viewer_grouped=grouped)
    handler.send_json(200, {"item": item})


def handle_routes(handler, conn: sqlite3.Connection, path: str, query: dict) -> bool:
    if handler.command in ("GET", "HEAD") and query.get("actions") == ["1"]:
        target = re.fullmatch(r"/api/(practices|artifacts)/([0-9a-fA-F-]{36})", path)
        if target:
            _send_item_actions(handler, conn, *target.groups())
            return True
    collection = re.fullmatch(r"/api/profile/([^/]+)/used", path)
    reaction_route = re.fullmatch(r"/api/(practices|replies|artifacts)/([^/]+)/(like|use)", path)
    if not collection and not reaction_route:
        return False
    from server import google_login
    from server.profiles import ensure_profile
    if collection:
        if handler.command not in ("GET", "HEAD"):
            handler.send_json(405, {"error": "Method not allowed."}); return True
        profile_id = collection.group(1)
        if not _ID.fullmatch(profile_id):
            handler.send_json(404, {"error": "Profile not found."}); return True
        if conn.execute("SELECT 1 FROM profiles WHERE id=?", (profile_id,)).fetchone() is None:
            handler.send_json(404, {"error": "Profile not found."}); return True
        from server.api import _bearer_actor
        actor = _bearer_actor(handler, conn)
        if actor is False:
            handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."}); return True
        viewer_id = actor["profile_id"] if actor else None
        viewer_grouped = actor is None
        if actor is None:
            subject = google_login.session_owner(handler)
            if subject:
                from server.groups import primary_id
                viewer_id = primary_id(conn, ensure_profile(conn, subject)["id"])
        items = list_used(conn, profile_id, viewer_id, viewer_grouped=viewer_grouped)
        handler.send_json(200, {"items": items})
        return True
    kind, target_id, reaction = reaction_route.groups()
    target_type = {"practices": "practice", "artifacts": "artifact", "replies": "reply"}[kind]
    if not _ID.fullmatch(target_id) or (reaction == "use" and target_type == "reply"):
        handler.send_json(404, {"error": "Reaction target not found."}); return True
    from server.api import _bearer_actor
    actor = _bearer_actor(handler, conn, write=True)
    if actor is False:
        handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."}); return True
    if actor:
        if actor["tier"] == "read-only":
            handler.send_json(403, {"error": "This access token is read-only."}); return True
        from server.profiles import get_profile
        profile = get_profile(conn, actor["profile_id"])
    else:
        from server.api import _same_origin
        if not _same_origin(handler):
            handler.send_json(403, {"error": "Requests must come from this site."}); return True
        subject = google_login.session_owner(handler)
        profile = ensure_profile(conn, subject) if subject else None
    if profile is None:
        handler.send_json(401, {"error": "Sign in to react."}); return True
    if reaction_route and handler.command not in ("POST", "DELETE"):
        handler.send_response(405); handler.send_header("Allow", "POST, DELETE"); handler.end_headers(); return True
    if _is_deleted(conn, target_type, target_id):
        handler.send_json(404, {"error": "Reaction target not found."}); return True
    if actor:
        from server.bots import can_read_item
        if not can_read_item(conn, actor, target_type, target_id):
            handler.send_json(404, {"error": "Reaction target not found."}); return True
    result = set_reaction(conn, profile["id"], target_type, target_id, reaction, handler.command == "POST", grouped=actor is None, human=actor is None)
    conn.commit()
    handler.send_json(200, result)
    return True
