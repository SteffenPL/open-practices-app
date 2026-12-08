"""Durable, reversible reactions to Practices and discussion replies."""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone

_ID = re.compile(r"^[0-9a-fA-F-]{36}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _is_deleted(conn: sqlite3.Connection, target_type: str, target_id: str) -> bool:
    table = {"practice": "practices", "reply": "practice_replies", "artifact": "artifacts"}[target_type]
    columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    if "deleted_at" not in columns:
        return False
    row = conn.execute(f"SELECT deleted_at FROM {table} WHERE id=?", (target_id,)).fetchone()
    return row is None or row["deleted_at"] is not None


def _viewer_members(conn: sqlite3.Connection, viewer_id: str | None, grouped: bool) -> set[str]:
    from server.groups import member_ids
    return set(member_ids(conn, viewer_id) if grouped else [viewer_id]) if viewer_id else set()


def decorate_practices(conn: sqlite3.Connection, items: list[dict], viewer_id: str | None = None, *, viewer_grouped: bool = True) -> list[dict]:
    from server.groups import primary_id
    viewer_members = _viewer_members(conn, viewer_id, viewer_grouped)
    for item in items:
        if _is_deleted(conn, "practice", item["id"]):
            item["like_count"] = 0; item["liked_by_me"] = False
            item["use_count"] = 0; item["used_by_me"] = False; item["used_at"] = None
            continue
        rows = conn.execute(
            "SELECT reaction, profile_id, created_at FROM practice_reactions WHERE target_type='practice' AND target_id=?",
            (item["id"],),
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


def decorate_artifacts(conn: sqlite3.Connection, items: list[dict], viewer_id: str | None = None, *, viewer_grouped: bool = True) -> list[dict]:
    from server.groups import primary_id
    viewer_members = _viewer_members(conn, viewer_id, viewer_grouped)
    for item in items:
        rows = conn.execute("SELECT reaction,profile_id FROM practice_reactions WHERE target_type='artifact' AND target_id=?", (item["id"],)).fetchall()
        likes = [row for row in rows if row["reaction"] == "like"]
        uses = [row for row in rows if row["reaction"] == "use"]
        item["like_count"] = len({primary_id(conn, row["profile_id"]) for row in likes})
        item["liked_by_me"] = bool(viewer_members and any(row["profile_id"] in viewer_members for row in likes))
        item["use_count"] = len({primary_id(conn, row["profile_id"]) for row in uses})
        item["used_by_me"] = bool(viewer_members and any(row["profile_id"] in viewer_members for row in uses))
    return items


def set_reaction(conn: sqlite3.Connection, profile_id: str, target_type: str, target_id: str, reaction: str, active: bool, grouped: bool = True) -> dict:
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
            f"INSERT INTO practice_reactions(profile_id,target_type,target_id,reaction,created_at) "
            f"SELECT ?,?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM practice_reactions WHERE {selector})",
            (owner, target_type, target_id, reaction, _now(), *params),
        )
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
        f"SELECT target_id, MIN(created_at) AS created_at FROM practice_reactions WHERE profile_id IN ({marks}) AND target_type='practice' AND reaction='use' GROUP BY target_id ORDER BY created_at DESC, target_id",
        members,
    ).fetchall()
    result = []
    for row in rows:
        if _is_deleted(conn, "practice", row["target_id"]):
            continue
        item = get_practice(conn, row["target_id"])
        if item is not None:
            item["used_at"] = row["created_at"]
            result.append(item)
    timestamps = {item["id"]: item["used_at"] for item in result}
    decorate_practices(conn, result, viewer_id, viewer_grouped=viewer_grouped)
    for item in result:
        item["used_at"] = timestamps[item["id"]]
    return result


def handle_routes(handler, conn: sqlite3.Connection, path: str, query: dict) -> bool:
    collection = re.fullmatch(r"/api/profile/([^/]+)/used", path)
    used_artifacts = re.fullmatch(r"/api/profile/([^/]+)/used-artifacts", path)
    reaction_route = re.fullmatch(r"/api/(practices|replies|artifacts)/([^/]+)/(like|use)", path)
    if not collection and not used_artifacts and not reaction_route:
        return False
    from server import google_login
    from server.profiles import ensure_profile
    if collection or used_artifacts:
        if handler.command not in ("GET", "HEAD"):
            handler.send_json(405, {"error": "Method not allowed."}); return True
        profile_id = (collection or used_artifacts).group(1)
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
        if used_artifacts:
            from server.groups import member_ids
            members = member_ids(conn, profile_id)
            marks = ",".join("?" for _ in members)
            rows = conn.execute(f"SELECT target_id,MIN(created_at) AS used_at FROM practice_reactions WHERE profile_id IN ({marks}) AND target_type='artifact' AND reaction='use' GROUP BY target_id ORDER BY used_at DESC", members).fetchall()
            items = []
            for row in rows:
                artifact = conn.execute("SELECT a.*,p.display_name,p.picture_url FROM artifacts a JOIN profiles p ON p.id=a.profile_id WHERE a.id=? AND a.deleted_at IS NULL", (row["target_id"],)).fetchone()
                if artifact:
                    items.append({"id":artifact["id"],"category":artifact["category"],"title":artifact["title"],"description":artifact["description"],"instructions":artifact["instructions"],"sourceUrl":artifact["source_url"],"profileId":artifact["profile_id"],"displayName":artifact["display_name"],"pictureUrl":artifact["picture_url"],"used_at":row["used_at"]})
            decorate_artifacts(conn, items, viewer_id, viewer_grouped=viewer_grouped)
            handler.send_json(200, {"items": items})
        else:
            handler.send_json(200, {"items": list_used(conn, profile_id, viewer_id, viewer_grouped=viewer_grouped)})
        return True
    kind, target_id, reaction = reaction_route.groups()
    target_type = {"practices": "practice", "replies": "reply", "artifacts": "artifact"}[kind]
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
    if target_type == "practice":
        target = conn.execute("SELECT id FROM practices WHERE id=?", (target_id,)).fetchone()
    elif target_type == "reply":
        target = conn.execute("SELECT id FROM practice_replies WHERE id=?", (target_id,)).fetchone()
    else:
        target = conn.execute("SELECT id FROM artifacts WHERE id=?", (target_id,)).fetchone()
    if target is None:
        handler.send_json(404, {"error": "Reaction target not found."}); return True
    if _is_deleted(conn, target_type, target_id):
        handler.send_json(404, {"error": "Reaction target not found."}); return True
    try:
        from server.atproto import ATProtoError, require_ready, stage
        require_ready(conn, profile["id"])
        active = handler.command == "POST"
        result = set_reaction(conn, profile["id"], target_type, target_id, reaction, active, grouped=actor is None)
        record_id = f"{target_type}:{target_id}:{reaction}"
        stage(conn, profile["id"], "reaction", record_id, "xyz.exe.open-practices.reaction", {
            "$type": "xyz.exe.open-practices.reaction", "id": record_id,
            "targetType": target_type, "targetId": target_id, "reaction": reaction,
            "active": active, "updatedAt": _now(),
            "appUrl": ("https" if handler.headers.get("X-Forwarded-Proto") == "https" else "http") + "://" + handler.headers.get("Host", "") + (f"/artifacts/{target_id}" if target_type == "artifact" else f"/#/practices/{target_id}"),
        })
    except ATProtoError as error:
        conn.rollback()
        handler.send_json(428, {"error": str(error)})
        return True
    conn.commit()
    from server.atproto import status
    handler.send_json(200, {**result, "atproto": status(conn, profile["id"])})
    return True
