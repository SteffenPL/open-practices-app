"""Authoring and maintenance API for Skills and Bundles."""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone

from server.listings import parse_github_source, verify_public_source

_UUID = re.compile(r"^[0-9a-fA-F-]{36}$")

def _slug(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "artifact"

def _allocate(conn, profile, category, title, exclude=None):
    base = _slug(title); slug = base; n = 2
    while conn.execute("SELECT 1 FROM artifacts WHERE profile_id=? AND category=? AND slug=? AND deleted_at IS NULL AND id != COALESCE(?, '')", (profile, category, slug, exclude)).fetchone():
        slug = f"{base}-{n}"; n += 1
    return slug

def _validate(data, category=None, *, verify_source=True):
    category = category or data.get("category")
    title, description, instructions = data.get("title"), data.get("description", ""), data.get("instructions", "")
    source = data.get("sourceUrl")
    if category not in ("skill", "bundle"): raise ValueError("Choose Skill or Bundle.")
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160: raise ValueError("Enter a title of 160 characters or fewer.")
    if not isinstance(description, str) or len(description) > 1000: raise ValueError("The description must be 1,000 characters or fewer.")
    if not isinstance(instructions, str): raise ValueError("Instructions must be rich text.")
    title, description, instructions = title.strip(), description.strip(), instructions.strip()
    parsed = parse_github_source(source) if isinstance(source, str) and source.strip() else None
    if parsed and verify_source:
        verify_public_source(parsed)
    try:
        document = json.loads(instructions) if instructions else None
    except (ValueError, RecursionError) as error:
        raise ValueError("Instructions must be valid rich text.") from error
    def has_content(node):
        if isinstance(node, dict):
            if node.get("type") == "text" and isinstance(node.get("text"), str) and node["text"].strip(): return True
            if node.get("type") in ("image", "attachment") and node.get("src"): return True
            return any(has_content(child) for child in node.values())
        if isinstance(node, list): return any(has_content(child) for child in node)
        return False
    meaningful = has_content(document)
    if document is not None:
        from server.practices import validate_body
        try:
            instructions = validate_body(document, "Skill" if category == "skill" else "Bundle")
            document = json.loads(instructions)
        except ValueError as error:
            # The editor sends an empty Lexical root for a GitHub-only artifact.
            if parsed and not meaningful and "Add text or an image" in str(error):
                instructions = ""
            else:
                raise
    if category == "skill" and meaningful and not description: raise ValueError("Add a short description for the agent instructions.")
    if not meaningful and not parsed: raise ValueError("Add instructions or link a public GitHub repository or folder.")
    return category, title, description, instructions, parsed

def handle_routes(handler, conn: sqlite3.Connection, path: str, query=None) -> bool:
    collection = re.fullmatch(r"/api/profile/([^/]+)/artifacts", path)
    if collection:
        if handler.command not in ("GET", "HEAD"):
            handler.send_response(405); handler.send_header("Allow", "GET, HEAD"); handler.end_headers(); return True
        profile_id = collection.group(1)
        from server.groups import member_ids
        members = member_ids(conn, profile_id)
        rows = conn.execute("SELECT a.*,p.display_name,b.name AS bot_name,eb.name AS editor_bot_name,ep.display_name AS editor_profile_name FROM artifacts a JOIN profiles p ON p.id=a.profile_id LEFT JOIN bots b ON b.id=a.actor_bot_id LEFT JOIN bots eb ON eb.id=a.editor_bot_id LEFT JOIN profiles ep ON ep.id=a.editor_profile_id WHERE a.profile_id IN ("+','.join('?' for _ in members)+") AND a.deleted_at IS NULL ORDER BY a.created_at DESC,a.id", members).fetchall()
        conn.commit()
        items=[]
        for r in rows:
            items.append({"id":r["id"],"profileId":r["profile_id"],"category":r["category"],"title":r["title"],"name":r["title"],"slug":r["slug"],"description":r["description"],"instructions":r["instructions"],"sourceUrl":r["source_url"],"githubOwner":r["github_owner"],"githubRepo":r["github_repo"],"githubFolder":r["github_folder"],"author":{"id":r["profile_id"],"type":r["actor_type"],"is_bot":r["actor_type"]=="bot","display_name":r["bot_name"] if r["actor_type"]=="bot" else r["display_name"] or "Open Practices contributor"},"editor":{"id":r["editor_profile_id"] or r["profile_id"],"type":r["editor_actor_type"],"is_bot":r["editor_actor_type"]=="bot","display_name":r["editor_bot_name"] if r["editor_actor_type"]=="bot" else r["editor_profile_name"] or r["display_name"]} if r["editor_actor_type"] else None})
        handler.send_json(200,{"items":items,"examples":{"skill":[{"name":"Anthropic Skills","url":"https://github.com/anthropics/skills/tree/main/skills"},{"name":"Matt Pocock's Skills","url":"https://github.com/mattpocock/skills"}],"bundle":[{"name":"Awesome Copilot","url":"https://github.com/github/awesome-copilot"},{"name":"Awesome Claude Skills","url":"https://github.com/ComposioHQ/awesome-claude-skills"}]}})
        return True
    if path != "/api/artifacts" and not re.fullmatch(r"/api/artifacts/[0-9a-fA-F-]{36}", path): return False
    if handler.command in ("GET", "HEAD") and path != "/api/artifacts":
        artifact_id = path.rsplit("/", 1)[-1]
        row = conn.execute("SELECT a.*, p.display_name FROM artifacts a JOIN profiles p ON p.id=a.profile_id WHERE a.id=?", (artifact_id,)).fetchone()
        if row is None:
            handler.send_json(404, {"error": "Artifact not found."})
        else:
            from server.public_artifacts import share_labeled_artifact
            labeled = share_labeled_artifact(conn, row)
            handler.send_json(200, {"item": {"id": artifact_id, "title": row["title"], "category": row["category"], "permalink": f"/artifacts/{artifact_id}", "sharePath": labeled["share_path"], "removed": bool(row["deleted_at"])}})
        return True
    if ((handler.command == "POST" and path != "/api/artifacts")
            or (handler.command in ("PATCH", "DELETE") and path == "/api/artifacts")):
        handler.send_response(405)
        handler.send_header("Allow", "POST on /api/artifacts; PATCH, DELETE on an artifact URL")
        handler.end_headers()
        return True
    if handler.command not in ("POST", "PATCH", "DELETE"):
        handler.send_response(405); handler.send_header("Allow", "POST, PATCH, DELETE"); handler.end_headers(); return True
    from server.api import _body, _same_origin, MAX_CONTRIBUTION_REQUEST_BYTES
    from server import google_login
    if not handler.headers.get("Authorization") and not _same_origin(handler):
        handler.send_json(403, {"error": "Requests must come from this site."}); return True
    actor = None
    auth = handler.headers.get("Authorization")
    if auth:
        if not auth.lower().startswith("bearer "):
            handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."}); return True
        from server.bots import resolve_token
        actor = resolve_token(conn, auth[7:].strip())
        if not actor: handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."}); return True
        if actor["tier"] == "read-only": handler.send_json(403, {"error": "This access token cannot maintain artifacts."}); return True
        profile_id = actor["profile_id"]
    else:
        subject = google_login.session_owner(handler)
        if not subject: handler.send_json(401, {"error": "Sign in to maintain artifacts."}); return True
        from server.profiles import ensure_profile
        profile_id = ensure_profile(conn, subject)["id"]
        from server.groups import primary_id
        profile_id = primary_id(conn, profile_id)
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    aid = path.rsplit("/",1)[-1] if path != "/api/artifacts" else None
    if aid and not _UUID.fullmatch(aid): conn.rollback(); handler.send_json(404,{"error":"Artifact not found."}); return True
    if handler.command == "POST":
        try:
            category,title,description,instructions,parsed=_validate(_body(handler, MAX_CONTRIBUTION_REQUEST_BYTES))
            fields=parsed[:4] if parsed else (None,None,"","")
            aid=str(uuid.uuid4()); slug=_allocate(conn,profile_id,category,title)
            conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,description,instructions,source_url,github_owner,github_repo,github_folder,github_ref,actor_type,actor_bot_id,editor_actor_type,editor_bot_id,editor_profile_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(aid,profile_id,category,title,slug,description,instructions,parsed[4] if parsed else None,*fields,"bot" if actor else "human",actor["bot_id"] if actor else None,"bot" if actor else "human",actor["bot_id"] if actor else None,profile_id))
            conn.commit(); handler.send_json(201,{"item":{"id":aid,"slug":slug,"title":title,"category":category,"permalink":f"/artifacts/{aid}"}})
        except (ValueError,UnicodeError,json.JSONDecodeError) as e: conn.rollback(); handler.send_json(400,{"error":str(e)})
        return True
    row=conn.execute("SELECT * FROM artifacts WHERE id=? AND deleted_at IS NULL",(aid,)).fetchone()
    allowed=False
    if row:
        if actor: allowed=row["profile_id"]==profile_id
        else:
            from server.groups import member_ids
            allowed=row["profile_id"] in member_ids(conn,profile_id)
    if not allowed: conn.rollback(); handler.send_json(404,{"error":"Artifact not found."}); return True
    if handler.command=="DELETE":
        conn.execute("UPDATE artifacts SET deleted_at=?,instructions='',description='',slug='!deleted-' || id WHERE id=?",(datetime.now(timezone.utc).isoformat(),aid)); conn.commit(); handler.send_json(200,{"deleted":True}); return True
    try:
        payload = _body(handler, MAX_CONTRIBUTION_REQUEST_BYTES)
        candidate_source = payload.get("sourceUrl")
        candidate_source = candidate_source.strip() if isinstance(candidate_source, str) else ""
        category,title,description,instructions,parsed=_validate(payload,row["category"],verify_source=candidate_source != (row["source_url"] or ""))
        fields=parsed[:4] if parsed else (None,None,"",""); slug=_allocate(conn,row["profile_id"],category,title,aid)
        conn.execute("UPDATE artifacts SET title=?,slug=?,description=?,instructions=?,source_url=?,github_owner=?,github_repo=?,github_folder=?,github_ref=?,editor_actor_type=?,editor_bot_id=?,editor_profile_id=? WHERE id=?",(title,slug,description,instructions,parsed[4] if parsed else None,*fields,"bot" if actor else "human",actor["bot_id"] if actor else None,profile_id,aid))
        conn.commit(); handler.send_json(200,{"item":{"id":aid,"slug":slug,"title":title,"category":category,"permalink":f"/artifacts/{aid}"}})
    except (ValueError,UnicodeError,json.JSONDecodeError) as e: conn.rollback(); handler.send_json(400,{"error":str(e)})
    return True
