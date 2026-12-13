"""Original-owner data exports for human contributors and admin bots."""
from __future__ import annotations

import json


def _rows(conn, sql: str, values=(), *, body=False):
    result = []
    for row in conn.execute(sql, values).fetchall():
        item = dict(row)
        if body and item.get("body") is not None:
            item["body"] = json.loads(item["body"])
        if "agents" in item:
            item["agents"] = json.loads(item["agents"])
        result.append(item)
    return result


def build_export(conn, profile_ids: list[str], *, include_identity_preferences: bool = False, actor=None) -> dict:
    """Read all export collections in the caller's open read transaction."""
    marks = ",".join("?" for _ in profile_ids)
    profiles = _rows(conn,
        f"SELECT id, display_name, picture_url, github_handle, created_at FROM profiles WHERE id IN ({marks}) ORDER BY id",
        profile_ids)
    practices = _rows(conn,
        f"SELECT id, author_profile_id AS profile_id, agents, body, published_at, updated_at, parent_practice_id, kind, deleted_at, author_actor_type, author_bot_id, editor_actor_type, editor_bot_id, editor_profile_id FROM practices WHERE author_profile_id IN ({marks}) ORDER BY published_at, id",
        profile_ids, body=True)
    replies = _rows(conn,
        f"SELECT id, author_profile_id AS profile_id, practice_id, artifact_id, body, published_at, updated_at, reply_to_id, deleted_at, author_actor_type, author_bot_id, editor_actor_type, editor_bot_id, editor_profile_id FROM practice_replies WHERE author_profile_id IN ({marks}) ORDER BY published_at, id",
        profile_ids, body=True)
    listings = _rows(conn,
        f"SELECT id, profile_id, category, name, source_url, github_owner, github_repo, github_folder, github_ref, created_at, actor_type, actor_bot_id FROM github_listings WHERE profile_id IN ({marks}) ORDER BY created_at, id",
        profile_ids)
    artifact_rows = _rows(conn,
        f"SELECT id, profile_id, category, title, agents, slug, description, reader_description, instructions, source_url, github_owner, github_repo, github_folder, github_ref, created_at, actor_type, actor_bot_id, editor_actor_type, editor_bot_id, editor_profile_id, deleted_at FROM artifacts WHERE profile_id IN ({marks}) ORDER BY created_at, id",
        profile_ids)
    artifact_ids = {item["id"] for item in artifact_rows}
    listings = [item for item in listings if item["id"] not in artifact_ids]
    active_artifacts = [item for item in artifact_rows if not item["deleted_at"]]
    from server.bots import can_read_item
    for item in active_artifacts:
        item["name"] = item["title"]
        if item["category"] == "bundle":
            links = conn.execute("""SELECT p.id FROM bundle_practices bp JOIN practices p ON p.id=bp.practice_id
                                    WHERE bp.bundle_id=? AND p.deleted_at IS NULL ORDER BY bp.position,p.id""", (item["id"],))
            item["practiceIds"] = [link["id"] for link in links if can_read_item(conn, actor, "practice", link["id"])]
    reactions = _rows(conn,
        f"SELECT profile_id, target_type, target_id, reaction, created_at FROM practice_reactions WHERE profile_id IN ({marks}) ORDER BY created_at, target_type, target_id, reaction",
        profile_ids)
    if actor and (actor["user_scope"] != "all" or actor["content_scope"] != "all"):
        reactions = [r for r in reactions if can_read_item(conn, actor, r["target_type"], r["target_id"])]
        for records, links in ((practices, {"parent_practice_id": "practice"}),
                               (replies, {"practice_id": "practice", "artifact_id": "artifact", "reply_to_id": "reply"})):
            for record in records:
                for field, kind in links.items():
                    if record[field] and not can_read_item(conn, actor, kind, record[field]):
                        record[field] = None
    bots = _rows(conn,
        f"SELECT id, owner_profile_id AS profile_id, name, picture_url, is_default, created_at FROM bots WHERE owner_profile_id IN ({marks}) ORDER BY created_at, id",
        profile_ids)
    tokens = _rows(conn,
        f"SELECT id, owner_profile_id AS profile_id, bot_id, name, tier, user_scope, content_scope, created_at, expires_at, parent_token_id, revoked_at FROM access_tokens WHERE owner_profile_id IN ({marks}) ORDER BY created_at, id",
        profile_ids)
    identity_preferences = []
    if include_identity_preferences:
        identity_preferences = _rows(conn,
            f"SELECT profile_id, display_name, picture_url, custom_display_name, custom_picture FROM profile_identity_preferences WHERE profile_id IN ({marks}) ORDER BY profile_id",
            profile_ids)
    return {"version": 1, "profiles": profiles, "identityPreferences": identity_preferences, "practices": practices, "replies": replies,
            "skills": [item for item in listings + active_artifacts if item["category"] == "skill"],
            "bundles": [item for item in listings + active_artifacts if item["category"] == "bundle"], "artifacts": artifact_rows,
            "likes": [item for item in reactions if item["reaction"] == "like"],
            "usedPractices": [item for item in reactions if item["reaction"] == "use"],
            "bots": bots, "tokens": tokens}


def handle_routes(handler, conn, path: str) -> bool:
    if path != "/api/profile/export":
        return False
    if handler.command not in ("GET", "HEAD"):
        handler.send_response(405)
        handler.send_header("Allow", "GET, HEAD")
        handler.end_headers()
        return True

    # Start the read transaction before resolving ownership so unlink/link changes
    # cannot give this response a mixture of pre- and post-change rows.
    conn.execute("BEGIN")
    authorization = handler.headers.get("Authorization")
    actor = None
    if authorization is not None:
        if not authorization.lower().startswith("bearer "):
            handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."})
            return True
        from server.bots import resolve_token
        actor = resolve_token(conn, authorization[7:].strip())
        if not actor:
            handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."})
            return True
        if actor["tier"] != "read-write-admin":
            handler.send_json(403, {"error": "A read-write-admin token is required to export data."})
            return True
        profile_ids = [actor["profile_id"]]
    else:
        from server.google_login import session_owner
        subject = session_owner(handler)
        if not subject:
            handler.send_json(401, {"error": "Sign in to export your data."})
            return True
        from server.profiles import ensure_profile
        from server.groups import member_ids
        profile_ids = member_ids(conn, ensure_profile(conn, subject)["id"])
    result = build_export(conn, profile_ids, include_identity_preferences=actor is None, actor=actor)
    conn.commit()
    handler.send_response(200)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Disposition", 'attachment; filename="open-practices-export.json"')
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    return True
