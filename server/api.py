"""Small extensible dispatcher for public and authenticated JSON APIs."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs

from server import google_login
from server.db import get_db
from server.practices import (MAX_DOCUMENT_BYTES, create_practice, create_reply, delete_contribution, get_practice,
                              list_children, list_practices, list_replies, update_contribution)

MAX_REQUEST_BYTES = 1_050_000
MAX_CONTRIBUTION_REQUEST_BYTES = MAX_DOCUMENT_BYTES + 50_000
PRACTICE_ID = re.compile(r"^[0-9a-fA-F-]{36}$")


def _same_origin(handler) -> bool:
    origin = handler.headers.get("Origin")
    host = handler.headers.get("Host", "")
    proto = handler.headers.get("X-Forwarded-Proto", "http").split(",", 1)[0].strip()
    if origin:
        return origin == f"{proto}://{host}" or (
            origin == "null" and handler.headers.get("Sec-Fetch-Site") == "same-origin"
        )
    return handler.headers.get("Sec-Fetch-Site") in ("same-origin", "none")


def _body(handler, max_bytes=MAX_REQUEST_BYTES):
    raw_length = handler.headers.get("Content-Length", "0")
    try:
        length = int(raw_length)
    except ValueError:
        raise ValueError("Invalid Content-Length.")
    if length < 0 or length > max_bytes:
        raise ValueError("Request body is too large.")
    raw = handler.rfile.read(length)
    try:
        data = json.loads(raw.decode("utf-8"))
    except RecursionError as exc:
        raise ValueError("JSON is too deeply nested.") from exc
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")
    return data


def _profile_for(handler, conn, *, write=False):
    subject = google_login.session_owner(handler)
    if subject is None:
        return None
    from server.profiles import ensure_profile
    if write and not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    profile = ensure_profile(conn, subject)
    from server.groups import primary_id
    from server.profiles import get_group_profile
    profile = get_group_profile(conn, profile["id"])
    if not write:
        conn.commit()
    return profile


def _bearer_actor(handler, conn, *, write=False):
    """Return a verified bot actor, or None when the request has no bearer token."""
    authorization = handler.headers.get("Authorization")
    if authorization is None:
        return None
    if not authorization.lower().startswith("bearer "):
        return False
    if write and not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    from server.bots import resolve_token
    actor = resolve_token(conn, authorization[7:].strip())
    return actor if actor else False


def _profile_for_actor(actor, conn):
    from server.profiles import get_profile
    return get_profile(conn, actor["profile_id"])


def _viewer_scope(handler, conn):
    """Resolve the viewer identity and whether linked human members count as them."""
    actor = _bearer_actor(handler, conn)
    if actor:
        return actor["profile_id"], False
    if actor is False:
        return None, False
    subject = google_login.session_owner(handler)
    if subject is None:
        return None, False
    from server.profiles import ensure_profile
    profile = ensure_profile(conn, subject)
    from server.groups import primary_id
    conn.commit()
    return primary_id(conn, profile["id"]), True


def _viewer_profile_id(handler, conn):
    """Compatibility helper for callers that only need the viewer profile ID."""
    return _viewer_scope(handler, conn)[0]


def _profile_dto(profile):
    return {
        "id": profile["id"],
        "displayName": profile["display_name"],
        "pictureUrl": profile["picture_url"],
        "githubHandle": profile["github_handle"],
    }


def _absolute_public_url(handler, path: str) -> str:
    """Build a public URL from the origin serving this request."""
    proto = handler.headers.get("X-Forwarded-Proto", "http").split(",", 1)[0].strip()
    if proto not in ("http", "https"):
        proto = "https"
    return f"{proto}://{handler.headers.get('Host', '')}{path}"


def handle_api(handler, path: str, query_string: str = "") -> bool:
    """Handle /api paths. Returns false only for paths outside this API."""
    if path != "/api" and not path.startswith("/api/"):
        return False
    query = parse_qs(query_string)
    if path == "/api/atproto/xrpc/com.atproto.identity.resolveHandle":
        if handler.command not in ("GET","HEAD"):
            _method_not_allowed(handler,"GET, HEAD")
            return True
        from server.atproto import ATProtoError, resolve_handle
        try:
            handler.send_json(200,resolve_handle(query.get("handle",[""])[0]))
        except ATProtoError as error:
            handler.send_json(400,{"error":str(error)})
        return True
    from server.preview import handle_routes as handle_preview_routes
    if handle_preview_routes(handler, path, query):
        return True
    conn = get_db()
    try:
        atproto_route = re.fullmatch(r"/api/atproto/(status|link|verify|unlink|retry|outbox|ack)", path)
        if atproto_route:
            from server.atproto import ATProtoError, acknowledge, pending, start_link, status, unlink, verify_link
            if not _same_origin(handler):
                handler.send_json(403, {"error": "Requests must come from this site."})
                return True
            if handler.headers.get("Authorization") is not None:
                handler.send_json(403, {"error": "AT Protocol identity linking is managed by the signed-in person."})
                return True
            subject = google_login.session_owner(handler)
            if subject is None:
                handler.send_json(401, {"error": "Sign in with Google first."})
                return True
            from server.profiles import ensure_profile
            from server.groups import primary_id
            profile = ensure_profile(conn, subject)
            owner_id = primary_id(conn, profile["id"])
            action = atproto_route.group(1)
            if action == "status" and handler.command in ("GET", "HEAD"):
                handler.send_json(200, status(conn, owner_id))
                return True
            if action == "outbox" and handler.command in ("GET", "HEAD"):
                handler.send_json(200, {"items":pending(conn,owner_id)})
                return True
            if handler.command != "POST":
                _method_not_allowed(handler, "GET, POST")
                return True
            if action == "link":
                try:
                    payload = _body(handler)
                    challenge = start_link(conn, owner_id, payload.get("did"))
                    handler.send_json(200, challenge)
                except (ValueError, UnicodeError, json.JSONDecodeError, ATProtoError) as error:
                    conn.rollback()
                    handler.send_json(400, {"error": str(error)})
                return True
            if action == "verify":
                try:
                    payload = _body(handler)
                    result = verify_link(conn, owner_id, payload.get("challengeId"))
                    handler.send_json(200,result)
                except (ValueError, UnicodeError, json.JSONDecodeError, ATProtoError) as error:
                    conn.rollback()
                    handler.send_json(400,{"error":str(error)})
                return True
            if action == "unlink":
                unlink(conn, owner_id)
                handler.send_json(200, {"linked": False, "ready": False})
                return True
            if action == "retry":
                handler.send_json(200, status(conn, owner_id))
                return True
            if action == "ack":
                try:
                    payload = _body(handler)
                    result = acknowledge(conn,owner_id,payload.get("id"),payload.get("uri"),payload.get("cid"))
                    handler.send_json(200,result)
                except (ValueError,TypeError,UnicodeError,json.JSONDecodeError,ATProtoError) as error:
                    conn.rollback()
                    handler.send_json(400,{"error":str(error)})
                return True
        from server.atproto import ATProtoError
        if path == "/api/profile/github-claim":
            if handler.command == "GET":
                if handler.headers.get("Authorization") is not None:
                    handler.send_json(403, {"error": "GitHub verification is managed by the profile owner."})
                    return True
                subject = google_login.session_owner(handler)
                if subject is None:
                    handler.send_json(401, {"error": "Sign in to view GitHub verification."})
                    return True
                from server.profiles import ensure_profile
                profile = ensure_profile(conn, subject)
                claim = conn.execute("SELECT github_login FROM github_account_claims WHERE profile_id=?", (profile["id"],)).fetchone()
                conn.commit()
                handler.send_json(200, {"verifiedLogin": claim[0] if claim else None})
                return True
            if handler.command != "DELETE":
                _method_not_allowed(handler, "GET, DELETE")
                return True
            # Claim management is reserved to the signed-in human; bearer tokens never inherit a cookie.
            if handler.headers.get("Authorization") is not None:
                handler.send_json(403, {"error": "Only the profile owner can disconnect GitHub verification."})
                return True
            if not _same_origin(handler):
                handler.send_json(403, {"error": "Requests must come from this site."})
                return True
            subject = google_login.session_owner(handler)
            if subject is None:
                handler.send_json(401, {"error": "Sign in to disconnect GitHub verification."})
                return True
            from server.profiles import ensure_profile
            profile = ensure_profile(conn, subject)
            claim = conn.execute("SELECT github_login FROM github_account_claims WHERE profile_id=?", (profile["id"],)).fetchone()
            if claim:
                conn.execute("DELETE FROM github_account_claims WHERE profile_id=?", (profile["id"],))
            conn.commit()
            handler.send_json(200, {"verified": False})
            return True
        from server.export import handle_routes as handle_export_routes
        if handle_export_routes(handler, conn, path):
            return True
        from server.groups import handle_routes as handle_group_routes
        if handle_group_routes(handler, conn, path, query):
            return True
        from server.bots import handle_routes as handle_bot_routes
        if handle_bot_routes(handler, conn, path, query):
            return True
        from server.reactions import handle_routes as handle_reaction_routes
        if handle_reaction_routes(handler, conn, path, query):
            return True
        from server.artifacts import handle_routes as handle_artifact_routes
        if handle_artifact_routes(handler, conn, path, query):
            return True
        from server.listings import handle_routes as handle_listing_routes
        if handle_listing_routes(handler, conn, path, query):
            return True
        if path == "/api/profiles/search":
            if handler.command not in ("GET", "HEAD"):
                _method_not_allowed(handler, "GET, HEAD")
                return True
            from server.profiles import search_public_profiles
            handler.send_json(200, {"items": search_public_profiles(conn, query.get("q", [""])[0])})
            return True
        if path == "/api/search":
            if handler.command not in ("GET", "HEAD"):
                _method_not_allowed(handler, "GET, HEAD")
                return True
            from server.search import search_destination
            try:
                results = search_destination(conn, query.get("url", [None])[0])
            except ValueError as exc:
                handler.send_json(400, {"error": str(exc)})
                return True
            handler.send_json(200, results)
            return True
        from server.artifact_citations import handle_route as handle_artifact_citation_route
        if handle_artifact_citation_route(handler, conn, path, query):
            return True
        if path == "/api/practices":
            if handler.command in ("GET", "HEAD"):
                try:
                    items, more = list_practices(conn, int(query.get("limit", [20])[0]), query.get("before", [None])[0], query.get("before_id", [None])[0])
                except (ValueError, TypeError):
                    handler.send_json(400, {"error": "Invalid feed pagination."})
                    return True
                from server.reactions import decorate_practices
                viewer_id, viewer_grouped = _viewer_scope(handler, conn)
                decorate_practices(conn, items, viewer_id, viewer_grouped=viewer_grouped)
                handler.send_json(200, {"items": items, "has_more": more})
                return True
            if handler.command == "POST":
                try:
                    data = _body(handler, MAX_CONTRIBUTION_REQUEST_BYTES)
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    handler.send_json(400, {"error": str(exc)})
                    return True
                actor = _bearer_actor(handler, conn, write=True)
                if actor is False:
                    handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."})
                    return True
                if actor and actor["tier"] == "read-only":
                    handler.send_json(403, {"error": "This access token is read-only."})
                    return True
                if not actor and not _same_origin(handler):
                    handler.send_json(403, {"error": "Requests must come from this site."})
                    return True
                profile = _profile_for_actor(actor, conn) if actor else _profile_for(handler, conn, write=True)
                if profile is None:
                    handler.send_json(401, {"error": "Sign in to publish a Practice."})
                    return True
                try:
                    from server.atproto import record_for, require_ready, stage
                    require_ready(conn, profile["id"])
                    parent_id = data.get("parent_practice_id")
                    if parent_id is not None:
                        parent = get_practice(conn, parent_id) if isinstance(parent_id, str) and PRACTICE_ID.fullmatch(parent_id) else None
                        if parent is None or parent["deleted"]:
                            raise ValueError("Parent Practice not found.")
                    subject_id = data.get("subject_artifact_id")
                    if subject_id is not None:
                        if not isinstance(subject_id, str) or not PRACTICE_ID.fullmatch(subject_id):
                            raise ValueError("Artifact subject not found.")
                        subject = conn.execute("SELECT id FROM artifacts WHERE id=? AND deleted_at IS NULL", (subject_id,)).fetchone()
                        if subject is None:
                            raise ValueError("Artifact subject not found.")
                    item = create_practice(conn, profile, data.get("body"), parent_id, actor, subject_id)
                    record = {"$type": "xyz.exe.open-practices.post", "id": item["id"], "kind": "practice",
                              "body": item["body"], "createdAt": item["published_at"],
                              "appUrl": _absolute_public_url(handler, item["permalink"])}
                    if parent_id:
                        record["parentId"] = parent_id
                        parent_author = get_practice(conn, parent_id)["author"]["id"]
                        parent_ref = record_for(conn, parent_author, "practice", parent_id)
                        if parent_ref:
                            record["reply"] = {"uri": parent_ref["uri"], "cid": parent_ref["cid"]}
                    if subject_id:
                        record["subject"] = {"appUrl": _absolute_public_url(handler, f"/artifacts/{subject_id}")}
                    stage(conn, profile["id"], "practice", item["id"], "xyz.exe.open-practices.post", record)
                except ATProtoError as exc:
                    conn.rollback()
                    handler.send_json(428, {"error": str(exc)})
                    return True
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    conn.rollback()
                    handler.send_json(400, {"error": str(exc)})
                    return True
                from server.reactions import decorate_practices
                decorate_practices(conn, [item], profile["id"], viewer_grouped=actor is None)
                conn.commit()
                from server.atproto import status
                handler.send_json(201, {"item": item, "atproto": status(conn, profile["id"])})
                return True
            _method_not_allowed(handler, "GET, HEAD, POST")
            return True

        if path.startswith("/api/practices/"):
            suffix = path[len("/api/practices/"):]
            context_match = re.fullmatch(r"([0-9a-fA-F-]{36})/context", suffix)
            if context_match:
                if handler.command not in ("GET", "HEAD"):
                    _method_not_allowed(handler, "GET, HEAD")
                    return True
                practice_id = context_match.group(1)
                item = get_practice(conn, practice_id)
                if item is None:
                    handler.send_json(404, {"error": "Practice not found."})
                    return True
                from server.content import read_content
                from server.artifact_citations import citations_for_body
                artifact_citations = citations_for_body(conn, item["body"]) if not item["deleted"] and item["body"] else []
                from server.artifact_citations import refresh_generated_citation_labels
                if not item["deleted"] and item["body"]:
                    refresh_generated_citation_labels(item["body"], artifact_citations)
                content = read_content(item["body"]) if not item["deleted"] and item["body"] else {"text": "", "source_urls": [], "image_references": []}
                base = f"/api/practices/{practice_id}"
                parent_id = item["parent_practice_id"]
                handler.send_json(200, {
                    "id": item["id"],
                    "text": content["text"],
                    "author": item["author"],
                    "editor": item["editor"],
                    "published_at": item["published_at"],
                    "updated_at": item["updated_at"],
                    "deleted": item["deleted"],
                    "deleted_at": item["deleted_at"],
                    "permalink": _absolute_public_url(handler, item["permalink"]),
                    "source_urls": content["source_urls"],
                    "image_references": content["image_references"],
                    "artifact_citations": artifact_citations,
                    "parent_permalink": _absolute_public_url(handler, item["parent_permalink"]) if item["parent_permalink"] else None,
                    "subject": {**item["subject"], "permalink": _absolute_public_url(handler, item["subject"]["permalink"])} if item["subject"] else None,
                    "links": {
                        "self": _absolute_public_url(handler, base + "/context"),
                        "discussion": _absolute_public_url(handler, base + "/replies"),
                        "parent_context": _absolute_public_url(handler, f"/api/practices/{parent_id}/context") if parent_id else None,
                        "parent_discussion": _absolute_public_url(handler, f"/api/practices/{parent_id}/replies") if parent_id else None,
                    },
                })
                return True
            contribution_match = re.fullmatch(r"([0-9a-fA-F-]{36})(?:/replies/([0-9a-fA-F-]{36}))?", suffix)
            if contribution_match and (handler.command in ("PATCH", "DELETE")):
                practice_id, reply_id = contribution_match.groups()
                kind, item_id = ("reply", reply_id) if reply_id else ("practice", practice_id)
                data = None
                if handler.command == "PATCH":
                    try:
                        data = _body(handler, MAX_CONTRIBUTION_REQUEST_BYTES)
                    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                        handler.send_json(400, {"error": str(exc)})
                        return True
                actor = _bearer_actor(handler, conn, write=True)
                if actor is False:
                    handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."})
                    return True
                if actor and actor["tier"] == "read-only":
                    handler.send_json(403, {"error": "This access token is read-only."})
                    return True
                if not actor and not _same_origin(handler):
                    handler.send_json(403, {"error": "Requests must come from this site."})
                    return True
                profile = _profile_for_actor(actor, conn) if actor else _profile_for(handler, conn, write=True)
                if profile is None:
                    handler.send_json(401, {"error": "Sign in to edit or delete contributions."})
                    return True
                if reply_id and not conn.execute("SELECT 1 FROM practice_replies WHERE id=? AND practice_id=?", (reply_id, practice_id)).fetchone():
                    handler.send_json(404, {"error": "Reply not found in this discussion."})
                    return True
                try:
                    from server.atproto import ATProtoError, record_for, require_ready, stage
                    require_ready(conn, profile["id"])
                    content_row = conn.execute("SELECT published_at FROM practices WHERE id=?", (item_id,)).fetchone() if kind == "practice" else conn.execute("SELECT published_at FROM practice_replies WHERE id=?", (item_id,)).fetchone()
                    created_at = content_row["published_at"] if content_row else ""
                    record_type = "practice" if kind == "practice" else "reply"
                    record_kind = "practice" if kind == "practice" else "comment"
                    app_url = _absolute_public_url(handler, f"/#/practices/{practice_id}" + (f"?reply={reply_id}" if reply_id else ""))
                    if handler.command == "PATCH":
                        if set(data) != {"body"}:
                            raise ValueError("Only the body can be changed.")
                        status, item = update_contribution(conn, kind, item_id, profile["id"], data["body"], actor)
                        if status == 200:
                            record={"$type":"xyz.exe.open-practices.post","id":item_id,"kind":record_kind,"body":item["body"],"createdAt":created_at,"updatedAt":item["updated_at"],"appUrl":app_url}
                            if kind == "reply":
                                record["parentId"] = practice_id
                                parent_author = get_practice(conn,practice_id)["author"]["id"]
                                target_ref = record_for(conn,parent_author,"practice",practice_id)
                                if target_ref: record["reply"] = {"uri":target_ref["uri"],"cid":target_ref["cid"]}
                            else:
                                parent_id = item.get("parent_practice_id")
                                if parent_id: record["parentId"] = parent_id
                            stage(conn, profile["id"], record_type, item_id, "xyz.exe.open-practices.post", record)
                            conn.commit()
                            handler.send_json(200, {"item": item})
                        elif status == 409:
                            handler.send_json(409, {"error": "The one-hour edit window has closed."})
                        else:
                            handler.send_json(status, {"error": "Contribution not found or not owned by this profile."})
                    else:
                        status = delete_contribution(conn, kind, item_id, profile["id"], actor)
                        if status == 204:
                            record={"$type":"xyz.exe.open-practices.post","id":item_id,"kind":record_kind,"body":None,"createdAt":created_at,"updatedAt":datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z"),"appUrl":app_url,"deleted":True}
                            if kind == "reply": record["parentId"] = practice_id
                            else:
                                parent_id = conn.execute("SELECT parent_practice_id FROM practices WHERE id=?",(item_id,)).fetchone()[0]
                                if parent_id: record["parentId"] = parent_id
                            stage(conn, profile["id"], record_type, item_id, "xyz.exe.open-practices.post", record)
                            conn.commit()
                            handler.send_response(204); handler.end_headers()
                        else:
                            handler.send_json(404, {"error": "Contribution not found or not owned by this profile."})
                except ATProtoError as exc:
                    conn.rollback()
                    handler.send_json(428, {"error":str(exc)})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    conn.rollback()
                    handler.send_json(400, {"error": str(exc)})
                return True
            reply_match = re.fullmatch(r"([0-9a-fA-F-]{36})/replies", suffix)
            if reply_match:
                practice_id = reply_match.group(1)
                if handler.command == "GET":
                    parent = get_practice(conn, practice_id)
                    if parent is None:
                        handler.send_json(404, {"error": "Practice not found."})
                    else:
                        from server.reactions import decorate_replies
                        viewer_id, viewer_grouped = _viewer_scope(handler, conn)
                        handler.send_json(200, {"items": decorate_replies(conn, list_replies(conn, practice_id), viewer_id, viewer_grouped=viewer_grouped)})
                    return True
                if handler.command == "POST":
                    try:
                        data = _body(handler, MAX_CONTRIBUTION_REQUEST_BYTES)
                    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                        handler.send_json(400, {"error": str(exc)})
                        return True
                    actor = _bearer_actor(handler, conn, write=True)
                    if actor is False:
                        handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."})
                        return True
                    if actor and actor["tier"] == "read-only":
                        handler.send_json(403, {"error": "This access token is read-only."})
                        return True
                    if not actor and not _same_origin(handler):
                        handler.send_json(403, {"error": "Requests must come from this site."})
                        return True
                    profile = _profile_for_actor(actor, conn) if actor else _profile_for(handler, conn, write=True)
                    if profile is None:
                        handler.send_json(401, {"error": "Sign in to reply."})
                        return True
                    parent = get_practice(conn, practice_id)
                    if parent is None or parent["deleted"]:
                        handler.send_json(404, {"error": "Practice not found."})
                        return True
                    try:
                        from server.atproto import record_for, require_ready, stage
                        require_ready(conn, profile["id"])
                        reply_to = data.get("reply_to_id")
                        if reply_to is not None:
                            target = next((item for item in list_replies(conn, practice_id) if item["id"] == reply_to), None)
                            if target is None:
                                raise ValueError("Reply target not found in this discussion.")
                        item = create_reply(conn, profile, practice_id, data.get("body"), reply_to, actor)
                        target = record_for(conn, parent["author"]["id"], "practice", practice_id)
                        record = {"$type": "xyz.exe.open-practices.post", "id": item["id"], "kind": "comment",
                                  "body": item["body"], "createdAt": item["published_at"],
                                  "appUrl": _absolute_public_url(handler, item["permalink"]), "parentId":practice_id}
                        if target:
                            record["reply"] = {"uri": target["uri"], "cid": target["cid"]}
                        stage(conn, profile["id"], "reply", item["id"], "xyz.exe.open-practices.post", record)
                    except ATProtoError as exc:
                        conn.rollback()
                        handler.send_json(428, {"error": str(exc)})
                        return True
                    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                        conn.rollback()
                        handler.send_json(400, {"error": str(exc)})
                        return True
                    from server.reactions import decorate_replies
                    decorate_replies(conn, [item], profile["id"], viewer_grouped=actor is None)
                    conn.commit()
                    from server.atproto import status
                    handler.send_json(201, {"item": item, "atproto": status(conn, profile["id"])})
                    return True
                _method_not_allowed(handler, "GET, POST")
                return True
            if handler.command not in ("GET", "HEAD"):
                _method_not_allowed(handler, "GET, HEAD")
                return True
            practice_id = suffix
            item = get_practice(conn, practice_id) if PRACTICE_ID.fullmatch(practice_id) else None
            if item is None:
                handler.send_json(404, {"error": "Practice not found."})
            else:
                from server.reactions import decorate_practices, decorate_replies
                viewer_id, viewer_grouped = _viewer_scope(handler, conn)
                decorate_practices(conn, [item], viewer_id, viewer_grouped=viewer_grouped)
                handler.send_json(200, {"item": item, "replies": decorate_replies(conn, list_replies(conn, practice_id), viewer_id, viewer_grouped=viewer_grouped), "child_practices": decorate_practices(conn, list_children(conn, practice_id), viewer_id, viewer_grouped=viewer_grouped)})
            return True

        if path == "/api/profile":
            if handler.command in ("GET", "HEAD"):
                actor = _bearer_actor(handler, conn)
                profile = _profile_for_actor(actor, conn) if actor and actor is not False else _profile_for(handler, conn)
                if actor is False:
                    handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."})
                    return True
                if profile is None:
                    handler.send_json(401, {"error": "Sign in to view your profile."})
                else:
                    handler.send_json(200, _profile_dto(profile))
                return True
            if handler.command == "PATCH":
                try:
                    data = _body(handler)
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    handler.send_json(400, {"error": str(exc)})
                    return True
                actor = _bearer_actor(handler, conn, write=True)
                if actor is False:
                    handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."})
                    return True
                if actor and actor["tier"] != "read-write-admin":
                    handler.send_json(403, {"error": "Changing the owner profile requires a read-write-admin access token."})
                    return True
                if not actor and not _same_origin(handler):
                    handler.send_json(403, {"error": "Requests must come from this site."})
                    return True
                profile = _profile_for_actor(actor, conn) if actor else _profile_for(handler, conn, write=True)
                if profile is None:
                    handler.send_json(401, {"error": "Sign in to update your profile."})
                    return True
                try:
                    from server.profiles import update_profile
                    updated = update_profile(conn, profile["id"], data, merged_view=not actor)
                    if updated is None:
                        handler.send_json(404, {"error": "Profile not found."})
                    else:
                        conn.commit()
                        handler.send_json(200, _profile_dto(updated))
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    conn.rollback()
                    handler.send_json(400, {"error": str(exc)})
                return True
            _method_not_allowed(handler, "GET, HEAD, PATCH")
            return True

        profile_collection = re.fullmatch(r"/api/profile/([^/]+)/(activity|practices)", path)
        if profile_collection:
            if handler.command not in ("GET", "HEAD"):
                _method_not_allowed(handler, "GET, HEAD")
                return True
            profile_id, collection = profile_collection.groups()
            from server.profiles import get_profile, list_profile_activity, list_profile_practices
            if get_profile(conn, profile_id) is None:
                handler.send_json(404, {"error": "Profile not found."})
                return True
            if collection == "practices":
                items = list_profile_practices(conn, profile_id)
                from server.reactions import decorate_practices
                viewer_id, viewer_grouped = _viewer_scope(handler, conn)
                decorate_practices(conn, items, viewer_id, viewer_grouped=viewer_grouped)
                handler.send_json(200, {"items": items})
            else:
                viewer_id, viewer_grouped = _viewer_scope(handler, conn)
                handler.send_json(200, {"items": list_profile_activity(conn, profile_id, viewer_id, viewer_grouped=viewer_grouped)})
            return True

        if path.startswith("/api/profile/"):
            if handler.command not in ("GET", "HEAD"):
                _method_not_allowed(handler, "GET, HEAD")
                return True
            from server.profiles import get_profile
            from server.groups import primary_id
            requested_id = path[len("/api/profile/"):]
            from server.profiles import get_group_profile
            profile = get_group_profile(conn, requested_id)
            if profile:
                handler.send_json(200, _profile_dto(profile))
            else:
                handler.send_json(404, {"error": "Profile not found."})
            return True

        handler.send_json(404, {"error": "Not found."})
        return True
    finally:
        conn.close()


def _method_not_allowed(handler, allowed):
    handler.send_response(405)
    handler.send_header("Allow", allowed)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.end_headers()
    handler.wfile.write(b'{"error":"Method not allowed."}')
