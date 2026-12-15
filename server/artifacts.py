"""Authoring and maintenance API for Skills and Bundles."""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from urllib.parse import quote
from datetime import datetime, timezone

from server.agents import encode_agents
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

def linked_practices(conn, artifact, actor=None):
    if artifact["category"] != "bundle":
        return []
    from server.bots import filter_items
    from server.content import read_content
    rows = conn.execute(
        """SELECT p.id,p.body,p.published_at FROM bundle_practices bp JOIN practices p ON p.id=bp.practice_id
           WHERE bp.bundle_id=? AND p.deleted_at IS NULL ORDER BY bp.position,p.id""",
        (artifact["id"],),
    ).fetchall()
    links = []
    for row in filter_items(conn, actor, "practice", rows):
        text = " ".join(read_content(json.loads(row["body"]))["text"].split())
        excerpt = text if len(text) <= 240 else text[:237].rstrip() + "…"
        links.append({"practice_id": row["id"], "permalink": "/#/practices/" + quote(row["id"], safe=""),
                      "excerpt": excerpt or "Practice", "published_at": row["published_at"]})
    return links


def git_publication_fields(conn, artifact_id):
    """Return optional Git ownership and Skill references for an artifact."""
    row = conn.execute("""SELECT i.id,i.source_id,i.item_key,s.source_available FROM git_source_items i
                         JOIN git_sources s ON s.id=i.source_id
                         WHERE i.artifact_id=? LIMIT 1""", (artifact_id,)).fetchone()
    if not row:
        return {"gitManaged": False, "sourceAvailable": True, "includedSkills": []}
    refs = conn.execute("""SELECT ref.skill_key,ref.position,a.id AS artifact_id,a.title
        FROM git_source_item_skills ref
        LEFT JOIN git_source_items other ON other.source_id=? AND other.item_key=ref.skill_key
        LEFT JOIN artifacts a ON a.id=other.artifact_id AND a.deleted_at IS NULL AND a.category='skill'
        WHERE ref.item_id=? ORDER BY ref.position""", (row["source_id"],row["id"])).fetchall()
    included=[]
    for ref in refs:
        if ref["artifact_id"]:
            included.append({"title":ref["title"],"url":"/artifacts/"+ref["artifact_id"]})
        elif ref["skill_key"].startswith(("https://","http://")):
            included.append({"title":ref["skill_key"],"url":ref["skill_key"]})
    return {"gitManaged": True, "sourceAvailable": bool(row["source_available"]), "includedSkills": included}


def read_artifacts(conn, where, params, viewer_id=None, *, viewer_grouped=True):
    """Read the card data used by profiles, URL search, and artifact detail."""
    from server.listings import _listing
    from server.reactions import decorate_items
    rows = conn.execute(f"""SELECT a.*, a.title AS name, COALESCE(g.primary_profile_id,p.id) AS share_owner, claim.github_login AS verified_login, p.display_name, p.display_name AS owner_name,
            p.picture_url AS owner_picture, b.name AS bot_name, b.picture_url AS bot_picture,
            eb.name AS editor_bot_name, eb.picture_url AS editor_bot_picture,
            ep.display_name AS editor_profile_name, ep.picture_url AS editor_picture,
            (SELECT COUNT(*) FROM practice_replies c WHERE c.artifact_id=a.id) AS comment_count
        FROM artifacts a JOIN profiles p ON p.id=a.profile_id
        LEFT JOIN profile_group_members g ON g.profile_id=p.id
        LEFT JOIN github_account_claims claim ON claim.profile_id=COALESCE(g.primary_profile_id,p.id)
        LEFT JOIN bots b ON b.id=a.actor_bot_id LEFT JOIN bots eb ON eb.id=a.editor_bot_id
        LEFT JOIN profiles ep ON ep.id=COALESCE(a.editor_profile_id,a.profile_id)
        WHERE {where} ORDER BY a.created_at DESC,a.id""", params)
    from server.groups import member_ids
    from server.public_artifacts import share_labeled_artifacts
    short_paths = {}
    loaded_groups = set()
    items = []
    for row in rows:
        group = (row["share_owner"], row["category"])
        if row["verified_login"] and group not in loaded_groups:
            members = member_ids(conn, group[0])
            marks = ",".join("?" for _ in members)
            namespace = conn.execute(
                f"SELECT id,profile_id,category,slug,created_at FROM artifacts WHERE profile_id IN ({marks}) AND category=? AND deleted_at IS NULL",
                (*members, group[1]),
            ).fetchall()
            short_paths.update({key: value["short_path"] for key, value in share_labeled_artifacts(conn, namespace).items()})
            loaded_groups.add(group)
        editor = _editor_identity(row)
        if editor:
            if editor["is_bot"]:
                editor.update(bot_id=row["editor_bot_id"], picture_url=row["editor_bot_picture"],
                              owner={"id":editor["id"], "display_name":row["editor_profile_name"], "picture_url":row["editor_picture"]})
            else:
                editor["picture_url"] = row["editor_picture"]
        items.append({**_listing(row), "agents": json.loads(row["agents"]), "title": row["title"], "slug": row["slug"],
                      "description": row["description"], "readerDescription": row["reader_description"],
                      "instructions": row["instructions"],
                      "instructionsUrl": f"/artifacts/{row['id']}?instructions=1" if row["category"] == "skill" else None,
                      "practices": linked_practices(conn, row),
                      "shortPath": short_paths.get(row["id"]), "permalink": "/artifacts/" + row["id"], "editor": editor,
                      "removed": bool(row["deleted_at"]), "comment_count": row["comment_count"]})
        git_fields=git_publication_fields(conn,row["id"])
        items[-1].update(git_fields)
        if not git_fields["sourceAvailable"]:
            items[-1]["description"] = ""
            items[-1]["readerDescription"] = ""
    return decorate_items(conn, items, "artifact", viewer_id, viewer_grouped=viewer_grouped)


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
    path = f"/u/{share_id}/{collection}/{current_slug}"
    return {"path": path, "shortPath": path if claim else None}

def _validate(data, category=None, *, verify_source=True):
    category = category or data.get("category")
    title, description, instructions = data.get("title"), data.get("description", ""), data.get("instructions", "")
    source = data.get("sourceUrl")
    if category not in ("skill", "bundle"): raise ValueError("Choose Skill or Bundle.")
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160: raise ValueError("Enter a title of 160 characters or fewer.")
    if not isinstance(description, str) or len(description) > 1000: raise ValueError("The description must be 1,000 characters or fewer.")
    reader_description = data.get("readerDescription", "")
    if not isinstance(reader_description, str) or len(reader_description) > 2000: raise ValueError("The human description must be 2,000 characters or fewer.")
    if not isinstance(instructions, str): raise ValueError("Instructions must be rich text.")
    title, description, reader_description, instructions = title.strip(), description.strip(), reader_description.strip(), instructions.strip()
    parsed = parse_github_source(source) if isinstance(source, str) and source.strip() else None
    if parsed and verify_source:
        verified = verify_public_source(parsed, prefer_skill_file=category == "skill")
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
    return category, title, description, reader_description, instructions, parsed


def _source_preview(handler, conn):
    from urllib.parse import urlsplit
    from server.api import _bearer_actor, _body, _viewer_scope
    from server.artifact_citations import _resolve
    from server.reactions import viewer_permissions
    from server.skill_sources import discover_skills
    from server.token_scope import restrict_read_connection

    actor = _bearer_actor(handler, conn)
    if actor is False:
        handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."})
        return
    if actor:
        restrict_read_connection(conn, actor)
    try:
        source_url = _body(handler, 8192).get("sourceUrl")
        if not isinstance(source_url, str) or not source_url.strip():
            raise ValueError("Paste a GitHub link or an Open Practices Skill link.")
        source_url = source_url.strip()
        if source_url.startswith("github.com/"):
            source_url = "https://" + source_url
        if urlsplit(source_url).hostname != "github.com":
            citation = _resolve(conn, source_url, handler)
            if not citation or citation["category"] != "skill":
                handler.send_json(404, {"error": "No published Skill was found at this link."})
                return
            viewer, grouped = _viewer_scope(handler, conn)
            item = read_artifacts(conn, "a.id=?", (citation["id"],), viewer, viewer_grouped=grouped)[0]
            item.update(viewer_permissions(handler, conn, viewer, grouped, item["profileId"], citation["id"]))
            handler.send_json(200, {"kind": "artifact", "item": item})
            return
        candidates = discover_skills(source_url)
        for candidate in candidates:
            owner, repo, folder, ref, _ = parse_github_source(candidate["sourceUrl"])
            # A slash-bearing branch is ambiguous in a GitHub URL. Compare the
            # combined ref/path with the verified fields stored at publication.
            matches = conn.execute("""
                SELECT id,title FROM artifacts WHERE category='skill' AND deleted_at IS NULL
                    AND github_owner=? COLLATE NOCASE AND github_repo=? COLLATE NOCASE
                    AND (source_url=? OR github_ref || '/' || github_folder=?
                         OR (github_folder=? AND github_ref='' AND source_url=?))
                ORDER BY created_at,id""",
                (owner, repo, candidate["sourceUrl"], ref + "/" + folder, folder, source_url))
            candidate["existingItems"] = [
                {"id": row["id"], "title": row["title"], "permalink": "/artifacts/" + row["id"]}
                for row in matches]
        handler.send_json(200, {"kind": "github", "candidates": candidates})
    except ValueError as error:
        handler.send_json(400, {"error": str(error)})


def _replace_bundle_practices(conn, bundle_id, category, practice_ids, actor=None):
    if category != "bundle":
        return
    if not isinstance(practice_ids, list) or any(not isinstance(value, str) for value in practice_ids):
        raise ValueError("Practice links must be a list of Practice IDs.")
    practice_ids = list(dict.fromkeys(practice_ids))
    if len(practice_ids) > 100:
        raise ValueError("A Bundle can link up to 100 Practices.")
    for position, practice_id in enumerate(practice_ids):
        practice = conn.execute("SELECT id,author_profile_id FROM practices WHERE id=? AND deleted_at IS NULL", (practice_id,)).fetchone()
        from server.bots import can_read_author
        if not practice or not can_read_author(conn, actor, practice["author_profile_id"], kind="practice", item_id=practice_id):
            raise ValueError("One of the selected Practices is unavailable.")
        conn.execute("INSERT INTO bundle_practices(bundle_id,practice_id,position) VALUES(?,?,?)", (bundle_id, practice_id, position))

def handle_routes(handler, conn: sqlite3.Connection, path: str, query=None) -> bool:
    if path == "/api/artifact-source-preview":
        if handler.command != "POST":
            handler.send_response(405); handler.send_header("Allow","POST"); handler.end_headers(); return True
        _source_preview(handler, conn)
        return True
    if path == "/api/artifacts" and handler.command in ("GET", "HEAD"):
        category = (query or {}).get("category", [None])[0]
        if category not in ("skill", "bundle"):
            handler.send_json(400, {"error": "Choose Skill or Bundle."})
            return True
        from server.api import _viewer_scope
        viewer, grouped = _viewer_scope(handler, conn)
        items = read_artifacts(
            conn,
            "a.category=? AND a.deleted_at IS NULL",
            (category,),
            viewer,
            viewer_grouped=grouped,
        )
        handler.send_json(200, {"items": items})
        return True
    if path == "/api/artifact-address":
        if handler.command not in ("GET", "HEAD"):
            handler.send_response(405); handler.send_header("Allow", "GET, HEAD"); handler.end_headers(); return True
        address = _preview_address(conn, query or {})
        if address is None: handler.send_json(400, {"error":"Enter a title and choose Skill or Bundle."})
        else: handler.send_json(200, address)
        return True
    collection = re.fullmatch(r"/api/profile/([^/]+)/artifacts", path)
    if collection:
        if handler.command not in ("GET", "HEAD"):
            handler.send_response(405); handler.send_header("Allow", "GET, HEAD"); handler.end_headers(); return True
        profile_id = collection.group(1)
        from server.groups import member_ids
        members = member_ids(conn, profile_id)
        from server.api import _viewer_scope
        viewer, grouped = _viewer_scope(handler, conn)
        marks = ",".join("?" for _ in members)
        items = read_artifacts(conn, f"a.profile_id IN ({marks}) AND a.deleted_at IS NULL", members, viewer, viewer_grouped=grouped)
        handler.send_json(200,{"items":items,"examples":{"skill":[{"name":"Anthropic Skills","url":"https://github.com/anthropics/skills/tree/main/skills"},{"name":"Matt Pocock's Skills","url":"https://github.com/mattpocock/skills"}],"bundle":[{"name":"Awesome Copilot","url":"https://github.com/github/awesome-copilot"},{"name":"Awesome Claude Skills","url":"https://github.com/ComposioHQ/awesome-claude-skills"}]}})
        return True
    if path != "/api/artifacts" and not re.fullmatch(r"/api/artifacts/[0-9a-fA-F-]{36}", path): return False
    if handler.command in ("GET", "HEAD") and path != "/api/artifacts":
        artifact_id = path.rsplit("/", 1)[-1]
        if (query or {}).get("detail") == ["1"]:
            from server.api import _viewer_scope
            from server.practices import list_replies
            from server.reactions import decorate_replies
            viewer, grouped = _viewer_scope(handler, conn)
            items = read_artifacts(conn, "a.id=? AND a.deleted_at IS NULL", (artifact_id,), viewer, viewer_grouped=grouped)
            if not items:
                handler.send_json(404, {"error": "Artifact not found."})
            else:
                from server.reactions import viewer_permissions
                items[0].update(viewer_permissions(handler, conn, viewer, grouped, items[0]["profileId"], artifact_id))
                comments = list_replies(conn, artifact_id, artifact=True)
                handler.send_json(200, {"item": items[0], "replies": decorate_replies(conn, comments, viewer, viewer_grouped=grouped)})
            return True
        row = conn.execute("SELECT a.*, p.display_name FROM artifacts a JOIN profiles p ON p.id=a.profile_id WHERE a.id=?", (artifact_id,)).fetchone()
        if row is None:
            handler.send_json(404, {"error": "Artifact not found."})
        else:
            # Keep permalink reads compact for agents and composer subject references.
            item = {"id": artifact_id, "title": row["title"], "category": row["category"],
                    "permalink": f"/artifacts/{artifact_id}", "removed": bool(row["deleted_at"])}
            if not row["deleted_at"]:
                git_fields=git_publication_fields(conn,artifact_id)
                if git_fields["gitManaged"]:
                    item.update(git_fields)
                item["readerDescription"] = row["reader_description"] if git_fields["sourceAvailable"] else ""
                if row["agents"] != "[]":
                    item["agents"] = json.loads(row["agents"])
            if row["category"] == "skill" and not row["deleted_at"]:
                item.update(description=row["description"] if item.get("sourceAvailable",True) else "", sourceUrl=row["source_url"], instructionsUrl=f"/artifacts/{artifact_id}?instructions=1")
            handler.send_json(200, {"item": item})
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
        if conn.execute("SELECT 1 FROM git_source_items WHERE artifact_id=?", (row["id"],)).fetchone():
            return False
        if actor:
            return row["profile_id"] == profile_id
        from server.groups import member_ids
        return row["profile_id"] in member_ids(conn, profile_id)

    if handler.command == "POST":
        try:
            payload = _body(handler, MAX_CONTRIBUTION_REQUEST_BYTES)
            category,title,description,reader_description,instructions,parsed=_validate(payload)
            conn.execute("BEGIN IMMEDIATE")
            fields=parsed[:4] if parsed else (None,None,"","")
            from server.groups import member_ids
            aid=str(uuid.uuid4()); slug=_allocate(conn,member_ids(conn,profile_id),category,title)
            created_at=datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
            conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,description,reader_description,instructions,source_url,github_owner,github_repo,github_folder,github_ref,actor_type,actor_bot_id,editor_actor_type,editor_bot_id,editor_profile_id,created_at,agents) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(aid,profile_id,category,title,slug,description,reader_description,instructions,parsed[4] if parsed else None,*fields,"bot" if actor else "human",actor["bot_id"] if actor else None,"bot" if actor else "human",actor["bot_id"] if actor else None,profile_id,created_at,encode_agents(payload.get("agents", []))))
            _replace_bundle_practices(conn, aid, category, payload.get("practiceIds", []), actor)
            conn.commit(); handler.send_json(201,{"item":{"id":aid,"slug":slug,"title":title,"category":category,"permalink":f"/artifacts/{aid}"}})
        except (ValueError,UnicodeError,json.JSONDecodeError) as e:
            if conn.in_transaction: conn.rollback()
            handler.send_json(400,{"error":str(e)})
        return True

    row=conn.execute("SELECT * FROM artifacts WHERE id=? AND deleted_at IS NULL",(aid,)).fetchone()
    if not may_maintain(row):
        handler.send_json(404,{"error":"Artifact not found."}); return True
    if handler.command=="DELETE":
        conn.execute("BEGIN IMMEDIATE")
        # Recheck after obtaining the write lock in case ownership changed.
        current=conn.execute("SELECT * FROM artifacts WHERE id=? AND deleted_at IS NULL",(aid,)).fetchone()
        if not may_maintain(current):
            conn.rollback(); handler.send_json(404,{"error":"Artifact not found."}); return True
        conn.execute("UPDATE artifacts SET deleted_at=?,agents='[]',instructions='',description='',reader_description='',slug='!deleted-' || id WHERE id=?",(datetime.now(timezone.utc).isoformat(),aid)); conn.commit(); handler.send_json(200,{"deleted":True}); return True
    try:
        payload = _body(handler, MAX_CONTRIBUTION_REQUEST_BYTES)
        candidate_source = payload.get("sourceUrl")
        candidate_source = candidate_source.strip() if isinstance(candidate_source, str) else ""
        category,title,description,reader_description,instructions,parsed=_validate(payload,row["category"],verify_source=candidate_source != (row["source_url"] or ""))
        if parsed and candidate_source == (row["source_url"] or ""):
            parsed = (row["github_owner"], row["github_repo"], row["github_folder"], row["github_ref"], parsed[4])
        conn.execute("BEGIN IMMEDIATE")
        current=conn.execute("SELECT * FROM artifacts WHERE id=? AND deleted_at IS NULL",(aid,)).fetchone()
        if not may_maintain(current):
            conn.rollback(); handler.send_json(404,{"error":"Artifact not found."}); return True
        if "readerDescription" not in payload:
            reader_description = current["reader_description"]
        fields=parsed[:4] if parsed else (None,None,"",""); slug=_allocate(conn,current["profile_id"],category,title,aid)
        conn.execute("UPDATE artifacts SET agents=?,title=?,slug=?,description=?,reader_description=?,instructions=?,source_url=?,github_owner=?,github_repo=?,github_folder=?,github_ref=?,editor_actor_type=?,editor_bot_id=?,editor_profile_id=? WHERE id=?",(encode_agents(payload["agents"]) if "agents" in payload else current["agents"],title,slug,description,reader_description,instructions,parsed[4] if parsed else None,*fields,"bot" if actor else "human",actor["bot_id"] if actor else None,profile_id,aid))
        if "practiceIds" in payload:
            existing = conn.execute("SELECT bp.practice_id,p.author_profile_id FROM bundle_practices bp JOIN practices p ON p.id=bp.practice_id WHERE bp.bundle_id=?", (aid,)).fetchall()
            for linked in existing:
                from server.bots import can_read_author
                if can_read_author(conn, actor, linked["author_profile_id"], kind="practice", item_id=linked["practice_id"]):
                    conn.execute("DELETE FROM bundle_practices WHERE bundle_id=? AND practice_id=?", (aid, linked["practice_id"]))
            _replace_bundle_practices(conn, aid, category, payload["practiceIds"], actor)
        conn.commit(); handler.send_json(200,{"item":{"id":aid,"slug":slug,"title":title,"category":category,"permalink":f"/artifacts/{aid}"}})
    except (ValueError,UnicodeError,json.JSONDecodeError) as e:
        if conn.in_transaction: conn.rollback()
        handler.send_json(400,{"error":str(e)})
    return True
