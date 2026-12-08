"""Authoring and maintenance API for Skills and Bundles."""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone

from server.listings import parse_github_source, verify_public_source

_UUID = re.compile(r"^[0-9a-fA-F-]{36}$")

def _editor_identity(row):
    actor_type = row["actor_type"]
    editor_type = row["editor_actor_type"]
    same_actor = (editor_type == actor_type and
                  (row["editor_bot_id"] == row["actor_bot_id"] if editor_type == "bot" else row["editor_profile_id"] == row["profile_id"]))
    if not editor_type or same_actor:
        return None
    return {"id":row["editor_profile_id"] or row["profile_id"],"type":editor_type,"is_bot":editor_type=="bot",
            "display_name":row["editor_bot_name"] if editor_type=="bot" else row["editor_profile_name"] or row["display_name"]}

def _slug(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "artifact"

def _allocate(conn, profile, category, title, exclude=None):
    base = _slug(title); slug = base; n = 2
    profiles = tuple(profile) if isinstance(profile, (list, tuple, set)) else (profile,)
    while conn.execute("SELECT 1 FROM artifacts WHERE profile_id IN (" + ",".join("?" for _ in profiles) + ") AND category=? AND slug=? AND deleted_at IS NULL AND id != COALESCE(?, '')", (*profiles, category, slug, exclude)).fetchone():
        slug = f"{base}-{n}"; n += 1
    return slug


def _preview_address(conn, query):
    from datetime import datetime, timezone
    from server.groups import member_ids, primary_id
    from server.public_artifacts import _combined_slugs
    profile = query.get("profileId", [""])[0]
    category = query.get("category", [""])[0]
    title = query.get("title", [""])[0]
    exclude = query.get("exclude", [""])[0]
    if category not in ("skill", "bundle") or not title.strip() or len(title.strip()) > 160:
        return None
    primary = primary_id(conn, profile)
    members = member_ids(conn, primary)
    current = conn.execute("SELECT profile_id,created_at FROM artifacts WHERE id=? AND deleted_at IS NULL", (exclude,)).fetchone() if exclude else None
    owner = current["profile_id"] if current else primary
    allocated_profiles = owner if current else members
    raw_slug = _allocate(conn, allocated_profiles, category, title, exclude or None)
    rows = [dict(row) for row in conn.execute(
        "SELECT id,profile_id,category,slug,created_at FROM artifacts WHERE profile_id IN (" + ",".join("?" for _ in members) + ") AND category=? AND deleted_at IS NULL AND id<>?",
        (*members, category, exclude),
    )]
    artifact_id = exclude or "ffffffff-ffff-4fff-8fff-ffffffffffff"
    created_at = current["created_at"] if current else datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    rows.append({"id":artifact_id,"profile_id":owner,"category":category,"slug":raw_slug,"created_at":created_at})
    current_slug = next(slug for row, slug in _combined_slugs(rows) if row["id"] == artifact_id)
    claim = conn.execute("SELECT github_login FROM github_account_claims WHERE profile_id=?", (primary,)).fetchone()
    share_id = claim[0] if claim else primary
    collection = "skills" if category == "skill" else "bundles"
    return f"/u/{share_id}/{collection}/{current_slug}"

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
        verified = verify_public_source(parsed)
        if isinstance(verified, tuple):
            parsed = verified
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
    global_collection = re.fullmatch(r"/api/(skills|bundles)", path)
    if global_collection:
        if handler.command not in ("GET", "HEAD"):
            handler.send_response(405); handler.send_header("Allow", "GET, HEAD"); handler.end_headers(); return True
        category = "skill" if global_collection.group(1) == "skills" else "bundle"
        rows = conn.execute("SELECT a.*,p.display_name,p.picture_url FROM artifacts a JOIN profiles p ON p.id=a.profile_id WHERE a.category=? AND a.deleted_at IS NULL ORDER BY a.created_at DESC,a.id DESC LIMIT 60", (category,)).fetchall()
        items = [{"id":r["id"],"profileId":r["profile_id"],"category":r["category"],"title":r["title"],"description":r["description"],"instructions":r["instructions"],"sourceUrl":r["source_url"],"githubRef":r["github_ref"],"createdAt":r["created_at"],"displayName":r["display_name"] or "Open Practices contributor","pictureUrl":r["picture_url"]} for r in rows]
        from server.api import _viewer_scope
        from server.reactions import decorate_artifacts
        viewer_id, viewer_grouped = _viewer_scope(handler, conn)
        decorate_artifacts(conn, items, viewer_id, viewer_grouped=viewer_grouped)
        handler.send_json(200, {"items":items})
        return True
    source_match = re.fullmatch(r"/api/artifacts/([0-9a-fA-F-]{36})/source", path)
    if source_match:
        if handler.command not in ("GET", "HEAD"):
            handler.send_response(405); handler.send_header("Allow", "GET, HEAD"); handler.end_headers(); return True
        row = conn.execute("SELECT github_owner,github_repo,github_folder,github_ref,source_url FROM artifacts WHERE id=? AND deleted_at IS NULL", (source_match.group(1),)).fetchone()
        if not row:
            handler.send_json(404, {"error":"Artifact not found."}); return True
        docs, inaccessible = ([], False)
        if row["source_url"]:
            from server.listings import read_public_documents
            docs, inaccessible = read_public_documents(row["github_owner"],row["github_repo"],row["github_folder"],row["github_ref"])
        handler.send_json(200, {"documents":docs,"inaccessible":inaccessible,"version":row["github_ref"] or "default branch","sourceUrl":row["source_url"]})
        return True
    if path == "/api/artifacts" and handler.command in ("GET", "HEAD"):
        category = (query or {}).get("category", [""])[0]
        if category not in ("skill", "bundle"):
            handler.send_json(400, {"error":"Choose category=skill or category=bundle."}); return True
        path = "/api/skills" if category == "skill" else "/api/bundles"
        return handle_routes(handler, conn, path, query)
    if path == "/api/artifact-address":
        if handler.command not in ("GET", "HEAD"):
            handler.send_response(405); handler.send_header("Allow", "GET, HEAD"); handler.end_headers(); return True
        address = _preview_address(conn, query or {})
        if address is None: handler.send_json(400, {"error":"Enter a title and choose Skill or Bundle."})
        else: handler.send_json(200, {"path":address})
        return True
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
            items.append({"id":r["id"],"profileId":r["profile_id"],"category":r["category"],"title":r["title"],"name":r["title"],"slug":r["slug"],"description":r["description"],"instructions":r["instructions"],"sourceUrl":r["source_url"],"githubOwner":r["github_owner"],"githubRepo":r["github_repo"],"githubFolder":r["github_folder"],"author":{"id":r["profile_id"],"type":r["actor_type"],"is_bot":r["actor_type"]=="bot","display_name":r["bot_name"] if r["actor_type"]=="bot" else r["display_name"] or "Open Practices contributor"},"editor":_editor_identity(r)})
        handler.send_json(200,{"items":items,"examples":{"skill":[{"name":"Anthropic Skills","url":"https://github.com/anthropics/skills/tree/main/skills"},{"name":"Matt Pocock's Skills","url":"https://github.com/mattpocock/skills"}],"bundle":[{"name":"Awesome Copilot","url":"https://github.com/github/awesome-copilot"},{"name":"Awesome Claude Skills","url":"https://github.com/ComposioHQ/awesome-claude-skills"}]}})
        return True
    if path != "/api/artifacts" and not re.fullmatch(r"/api/artifacts/[0-9a-fA-F-]{36}", path): return False
    if handler.command in ("GET", "HEAD") and path != "/api/artifacts":
        artifact_id = path.rsplit("/", 1)[-1]
        row = conn.execute("SELECT a.*, p.display_name FROM artifacts a JOIN profiles p ON p.id=a.profile_id WHERE a.id=?", (artifact_id,)).fetchone()
        if row is None:
            handler.send_json(404, {"error": "Artifact not found."})
        else:
            # The composer needs only this compact subject reference. Avoid
            # computing a collection address or returning editing metadata.
            handler.send_json(200, {"item": {"id": artifact_id, "profileId": row["profile_id"], "category":row["category"], "title": row["title"], "description":row["description"], "instructions":row["instructions"], "sourceUrl":row["source_url"], "githubRef":row["github_ref"], "displayName":row["display_name"] or "Open Practices contributor", "permalink": f"/artifacts/{artifact_id}", "removed": bool(row["deleted_at"])}})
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
    from server.atproto import ATProtoError, require_ready, stage, status as atproto_status
    # Profile/token resolution can open an implicit transaction. End it before
    # validating a submitted GitHub source, which may make anonymous network calls.
    if conn.in_transaction:
        conn.commit()
    aid = path.rsplit("/",1)[-1] if path != "/api/artifacts" else None
    if aid and not _UUID.fullmatch(aid):
        handler.send_json(404,{"error":"Artifact not found."}); return True

    def may_maintain(row):
        if row is None:
            return False
        if actor:
            return row["profile_id"] == profile_id
        from server.groups import member_ids
        return row["profile_id"] in member_ids(conn, profile_id)

    if handler.command == "POST":
        try:
            require_ready(conn, profile_id)
            category,title,description,instructions,parsed=_validate(_body(handler, MAX_CONTRIBUTION_REQUEST_BYTES))
            conn.execute("BEGIN IMMEDIATE")
            fields=parsed[:4] if parsed else (None,None,"","")
            from server.groups import member_ids
            aid=str(uuid.uuid4()); slug=_allocate(conn,member_ids(conn,profile_id),category,title)
            created_at=datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
            conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,description,instructions,source_url,github_owner,github_repo,github_folder,github_ref,actor_type,actor_bot_id,editor_actor_type,editor_bot_id,editor_profile_id,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(aid,profile_id,category,title,slug,description,instructions,parsed[4] if parsed else None,*fields,"bot" if actor else "human",actor["bot_id"] if actor else None,"bot" if actor else "human",actor["bot_id"] if actor else None,profile_id,created_at))
            record={"$type":"xyz.exe.open-practices.artifact","id":aid,"category":category,"title":title,"whenToUse":description,"content":instructions,"createdAt":created_at}
            if parsed:
                record["sourceUrl"] = parsed[4]
                if parsed[3]: record["version"] = parsed[3]
            stage(conn,profile_id,"artifact",aid,"xyz.exe.open-practices.artifact",record)
            conn.commit(); handler.send_json(201,{"item":{"id":aid,"slug":slug,"title":title,"category":category,"permalink":f"/artifacts/{aid}"},"atproto":atproto_status(conn,profile_id)})
        except ATProtoError as e:
            if conn.in_transaction: conn.rollback()
            handler.send_json(428,{"error":str(e)})
        except (ValueError,UnicodeError,json.JSONDecodeError) as e:
            if conn.in_transaction: conn.rollback()
            handler.send_json(400,{"error":str(e)})
        return True

    row=conn.execute("SELECT * FROM artifacts WHERE id=? AND deleted_at IS NULL",(aid,)).fetchone()
    if not may_maintain(row):
        handler.send_json(404,{"error":"Artifact not found."}); return True
    try:
        require_ready(conn, profile_id)
    except ATProtoError as error:
        handler.send_json(428,{"error":str(error)}); return True
    if handler.command=="DELETE":
        conn.execute("BEGIN IMMEDIATE")
        # Recheck after obtaining the write lock in case ownership changed.
        current=conn.execute("SELECT * FROM artifacts WHERE id=? AND deleted_at IS NULL",(aid,)).fetchone()
        if not may_maintain(current):
            conn.rollback(); handler.send_json(404,{"error":"Artifact not found."}); return True
        deleted_at=datetime.now(timezone.utc).isoformat()
        conn.execute("UPDATE artifacts SET deleted_at=?,instructions='',description='',slug='!deleted-' || id WHERE id=?",(deleted_at,aid)); stage(conn,profile_id,"artifact",aid,"xyz.exe.open-practices.artifact",{"$type":"xyz.exe.open-practices.artifact","id":aid,"category":current["category"],"title":current["title"],"whenToUse":"","content":"","createdAt":current["created_at"],"updatedAt":deleted_at,"deleted":True}); conn.commit(); handler.send_json(200,{"deleted":True,"atproto":atproto_status(conn,profile_id)}); return True
    try:
        payload = _body(handler, MAX_CONTRIBUTION_REQUEST_BYTES)
        candidate_source = payload.get("sourceUrl")
        candidate_source = candidate_source.strip() if isinstance(candidate_source, str) else ""
        category,title,description,instructions,parsed=_validate(payload,row["category"],verify_source=candidate_source != (row["source_url"] or ""))
        if parsed and candidate_source == (row["source_url"] or ""):
            parsed = (row["github_owner"], row["github_repo"], row["github_folder"], row["github_ref"], parsed[4])
        conn.execute("BEGIN IMMEDIATE")
        current=conn.execute("SELECT * FROM artifacts WHERE id=? AND deleted_at IS NULL",(aid,)).fetchone()
        if not may_maintain(current):
            conn.rollback(); handler.send_json(404,{"error":"Artifact not found."}); return True
        fields=parsed[:4] if parsed else (None,None,"",""); slug=_allocate(conn,current["profile_id"],category,title,aid)
        conn.execute("UPDATE artifacts SET title=?,slug=?,description=?,instructions=?,source_url=?,github_owner=?,github_repo=?,github_folder=?,github_ref=?,editor_actor_type=?,editor_bot_id=?,editor_profile_id=? WHERE id=?",(title,slug,description,instructions,parsed[4] if parsed else None,*fields,"bot" if actor else "human",actor["bot_id"] if actor else None,profile_id,aid))
        record={"$type":"xyz.exe.open-practices.artifact","id":aid,"category":category,"title":title,"whenToUse":description,"content":instructions,"createdAt":current["created_at"],"updatedAt":datetime.now(timezone.utc).isoformat()}
        if parsed:
            record["sourceUrl"] = parsed[4]
            if parsed[3]: record["version"] = parsed[3]
        stage(conn,profile_id,"artifact",aid,"xyz.exe.open-practices.artifact",record)
        conn.commit(); handler.send_json(200,{"item":{"id":aid,"slug":slug,"title":title,"category":category,"permalink":f"/artifacts/{aid}"},"atproto":atproto_status(conn,profile_id)})
    except ATProtoError as e:
        if conn.in_transaction: conn.rollback()
        handler.send_json(428,{"error":str(e)})
    except (ValueError,UnicodeError,json.JSONDecodeError) as e:
        if conn.in_transaction: conn.rollback()
        handler.send_json(400,{"error":str(e)})
    return True
