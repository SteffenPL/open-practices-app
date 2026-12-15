"""Small extensible dispatcher for public and authenticated JSON APIs."""
from __future__ import annotations

import json
import re
from urllib.parse import parse_qs

from server import google_login
from server.agents import encode_agents
from server.db import get_db
from server.practices import (MAX_DOCUMENT_BYTES, create_practice, create_reply, delete_contribution, get_practice, get_reply,
                              list_children, list_practices, list_replies, set_accepted_answer, update_contribution)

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


def _profile_dto(conn, profile):
    # github_handle is retained on profiles for old records and OAuth compatibility,
    # but only an active OAuth claim is a public GitHub identity.
    from server.profiles import verified_github_login
    verified_login = verified_github_login(conn, profile["id"])
    return {
        "id": profile["id"],
        "displayName": profile["display_name"],
        "pictureUrl": profile["picture_url"],
        "githubHandle": verified_login,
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
    from server.preview import handle_routes as handle_preview_routes
    if handler.headers.get("Authorization") is None and handle_preview_routes(handler, path, query):
        return True
    conn = get_db()
    try:
        from server.profile_pictures import PICTURE_PATH, serve_picture
        picture = PICTURE_PATH.fullmatch(path)
        if picture:
            if handler.command in ("GET", "HEAD"):
                serve_picture(handler, conn, picture[1])
            else:
                _method_not_allowed(handler, "GET, HEAD")
            return True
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
        if path in ("/api/profile/inbox-status", "/api/inbox/open"):
            is_open = path == "/api/inbox/open"
            allowed = "POST" if is_open else "GET, HEAD"
            if handler.command not in (("POST",) if is_open else ("GET", "HEAD")):
                _method_not_allowed(handler, allowed)
                return True
            if handler.headers.get("Authorization") is not None:
                handler.send_json(403, {"error": "Inbox read state is available to the signed-in human only."})
                return True
            if is_open and not _same_origin(handler):
                handler.send_json(403, {"error": "Requests must come from this site."})
                return True
            subject = google_login.session_owner(handler)
            if subject is None:
                handler.send_json(401, {"error": "Sign in to view your inbox."})
                return True
            from server.profiles import ensure_profile
            from server.inbox import inbox_status, open_inbox
            if is_open:
                conn.execute("BEGIN IMMEDIATE")
                profile_id = ensure_profile(conn, subject)["id"]
                result = open_inbox(conn, profile_id)
                conn.commit()
            else:
                profile = conn.execute("SELECT id FROM profiles WHERE google_subject=?", (subject,)).fetchone()
                if profile is None:
                    handler.send_json(200, {"hasUnread": False})
                    return True
                profile_id = profile["id"]
                result = inbox_status(conn, profile_id)
            handler.send_json(200, result)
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
        reader = None
        if handler.command in ("GET", "HEAD") and handler.headers.get("Authorization") is not None:
            if not conn.in_transaction:
                conn.execute("BEGIN")
            reader = _bearer_actor(handler, conn)
            if not reader:
                handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."})
                return True
            from server.token_scope import restrict_read_connection
            restrict_read_connection(conn, reader)
            if path == "/api/preview":
                if reader["user_scope"] != "all" or reader["content_scope"] != "all":
                    handler.send_json(403, {"error": "URL previews require an unrestricted read scope."})
                    return True
                return handle_preview_routes(handler, path, query)
        if path == "/api/inbox":
            if handler.command not in ("GET", "HEAD"):
                _method_not_allowed(handler, "GET, HEAD")
                return True
            if reader:
                profile_id = reader["profile_id"]
            else:
                subject = google_login.session_owner(handler)
                if subject is None:
                    handler.send_json(401, {"error": "Sign in to view your inbox."})
                    return True
                from server.profiles import ensure_profile
                profile_id = ensure_profile(conn, subject)["id"]
                conn.commit()
            from server.inbox import list_inbox
            try:
                result = list_inbox(conn, profile_id, query.get("cursor", [None])[0], actor=reader)
            except ValueError as exc:
                handler.send_json(400, {"error": str(exc)})
                return True
            handler.send_json(200, result)
            return True

        from server.reactions import handle_routes as handle_reaction_routes
        if handle_reaction_routes(handler, conn, path, query):
            return True
        from server.artifacts import handle_routes as handle_artifact_routes
        if handle_artifact_routes(handler, conn, path, query):
            return True
        from server.git_sources import handle_routes as handle_git_source_routes
        if handle_git_source_routes(handler, conn, path, query):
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
            from server.search import search_destination, search_text
            try:
                viewer, grouped = _viewer_scope(handler, conn)
                if query.get("url"):
                    results = search_destination(conn, query["url"][0], viewer, viewer_grouped=grouped)
                else:
                    results = search_text(conn, query.get("q", [""])[0], viewer, viewer_grouped=grouped)
            except ValueError as exc:
                handler.send_json(400, {"error": str(exc)})
                return True
            handler.send_json(200, results)
            return True
        from server.artifact_citations import handle_route as handle_artifact_citation_route
        if handle_artifact_citation_route(handler, conn, path, query):
            return True
        if path == "/api/feed":
            if handler.command not in ("GET", "HEAD"):
                _method_not_allowed(handler, "GET, HEAD")
                return True
            from server.feed import read_feed
            viewer, grouped = _viewer_scope(handler, conn)
            try:
                limit = int(query.get("limit", [20])[0])
            except ValueError:
                handler.send_json(400, {"error": "Invalid feed pagination."})
                return True
            handler.send_json(200, read_feed(conn, viewer, grouped, limit, query.get("before", [None])[0], query.get("before_id", [""])[0]))
            return True
        if path == "/api/practices":
            if handler.command in ("GET", "HEAD"):
                try:
                    requested_kind = query.get("kind", [None])[0]
                    if requested_kind not in (None, "practice", "question"):
                        handler.send_json(400, {"error": "Choose Practice or Question."})
                        return True
                    items, more = list_practices(conn, int(query.get("limit", [20])[0]), query.get("before", [None])[0], query.get("before_id", [None])[0], requested_kind)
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
                    parent_id = data.get("parent_practice_id")
                    if parent_id is not None:
                        parent = get_practice(conn, parent_id) if isinstance(parent_id, str) and PRACTICE_ID.fullmatch(parent_id) else None
                        if parent is None or parent["deleted"]:
                            raise ValueError("Parent Practice not found.")
                        if actor:
                            from server.bots import can_read_item
                            if not can_read_item(conn, actor, "practice", parent_id):
                                raise ValueError("Parent Practice not found.")
                    subject_id = data.get("subject_artifact_id")
                    if subject_id is not None:
                        if not isinstance(subject_id, str) or not PRACTICE_ID.fullmatch(subject_id):
                            raise ValueError("Artifact subject not found.")
                        subject = conn.execute("SELECT id FROM artifacts WHERE id=? AND deleted_at IS NULL", (subject_id,)).fetchone()
                        if subject is None:
                            raise ValueError("Artifact subject not found.")
                        if actor:
                            from server.bots import can_read_item
                            if not can_read_item(conn, actor, "artifact", subject_id):
                                raise ValueError("Artifact subject not found.")
                    kind = data.get("kind", "practice")
                    if kind not in ("practice", "question"):
                        raise ValueError("Choose Practice or Question.")
                    if kind == "question" and (parent_id or subject_id):
                        raise ValueError("Questions cannot be replies to another item.")
                    item = create_practice(conn, profile, data.get("body"), parent_id, actor, subject_id, encode_agents(data.get("agents", [])), kind)
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    conn.rollback()
                    handler.send_json(400, {"error": str(exc)})
                    return True
                from server.reactions import decorate_practices
                decorate_practices(conn, [item], profile["id"], viewer_grouped=actor is None)
                conn.commit()
                handler.send_json(201, {"item": item})
                return True
            _method_not_allowed(handler, "GET, HEAD, POST")
            return True

        artifact_comments = re.fullmatch(r"/api/artifacts/([0-9a-fA-F-]{36})/comments(?:/([0-9a-fA-F-]{36}))?", path)
        if path.startswith("/api/practices/") or artifact_comments:
            if artifact_comments:
                artifact_id, comment_id = artifact_comments.groups()
                if conn.execute("SELECT 1 FROM artifacts WHERE id=? AND deleted_at IS NULL", (artifact_id,)).fetchone() is None:
                    handler.send_json(404, {"error": "Artifact not found."})
                    return True
                suffix = artifact_id + "/replies" + ("/" + comment_id if comment_id else "")
            else:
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
            accepted_match = re.fullmatch(r"([0-9a-fA-F-]{36})/accepted-answer", suffix)
            if accepted_match:
                if handler.command != "POST":
                    _method_not_allowed(handler, "POST")
                    return True
                try:
                    data = _body(handler, MAX_REQUEST_BYTES)
                    if set(data) != {"kind", "id"}:
                        raise ValueError("Provide the accepted answer kind and id.")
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
                    handler.send_json(401, {"error": "Sign in to accept an answer."})
                    return True
                answer_kind, answer_id = data.get("kind"), data.get("id")
                if answer_id is not None and (not isinstance(answer_id, str) or not PRACTICE_ID.fullmatch(answer_id)):
                    handler.send_json(400, {"error": "Invalid answer id."})
                    return True
                if actor and answer_id is not None:
                    from server.token_scope import restrict_read_connection
                    restrict_read_connection(conn, actor)
                try:
                    status, accepted = set_accepted_answer(conn, accepted_match.group(1), profile["id"], answer_kind, answer_id, actor)
                except ValueError as exc:
                    conn.rollback()
                    handler.send_json(400, {"error": str(exc)})
                    return True
                if status != 200:
                    handler.send_json(status, {"error": "Question or answer not found, or Question not owned by this profile."})
                    return True
                conn.commit()
                handler.send_json(200, {"accepted_answer": accepted})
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
                parent_column = "artifact_id" if artifact_comments else "practice_id"
                if reply_id and not conn.execute(f"SELECT 1 FROM practice_replies WHERE id=? AND {parent_column}=?", (reply_id, practice_id)).fetchone():
                    handler.send_json(404, {"error": "Comment not found in this discussion."})
                    return True
                try:
                    if handler.command == "PATCH":
                        if set(data) != {"body"} and not (kind == "practice" and set(data) == {"body", "agents"}):
                            raise ValueError("Only the body can be changed.")
                        status, item = update_contribution(conn, kind, item_id, profile["id"], data["body"], actor, encode_agents(data["agents"]) if "agents" in data else None)
                        if status == 200:
                            if actor and (actor["user_scope"] != "all" or actor["content_scope"] != "all"):
                                from server.token_scope import restrict_read_connection
                                restrict_read_connection(conn, actor)
                                item = get_practice(conn, item_id) if kind == "practice" else get_reply(conn, item_id)
                            conn.commit()
                            handler.send_json(200, {"item": item})
                        else:
                            handler.send_json(status, {"error": "Contribution not found or not owned by this profile."})
                    else:
                        status = delete_contribution(conn, kind, item_id, profile["id"], actor)
                        if status == 204:
                            conn.commit()
                            handler.send_response(204); handler.end_headers()
                        else:
                            handler.send_json(404, {"error": "Contribution not found or not owned by this profile."})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    conn.rollback()
                    handler.send_json(400, {"error": str(exc)})
                return True
            reply_match = re.fullmatch(r"([0-9a-fA-F-]{36})/replies", suffix)
            if reply_match:
                practice_id = reply_match.group(1)
                if handler.command in ("GET", "HEAD"):
                    if not artifact_comments and get_practice(conn, practice_id) is None:
                        handler.send_json(404, {"error": "Practice not found."})
                    else:
                        from server.reactions import decorate_replies
                        viewer_id, viewer_grouped = _viewer_scope(handler, conn)
                        handler.send_json(200, {"items": decorate_replies(conn, list_replies(conn, practice_id, artifact=bool(artifact_comments)), viewer_id, viewer_grouped=viewer_grouped)})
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
                        handler.send_json(401, {"error": "Sign in to comment."})
                        return True
                    if artifact_comments:
                        parent = conn.execute("SELECT 1 FROM artifacts WHERE id=? AND deleted_at IS NULL", (practice_id,)).fetchone()
                    else:
                        parent = conn.execute("SELECT 1 FROM practices WHERE id=? AND deleted_at IS NULL", (practice_id,)).fetchone()
                    if parent is None:
                        handler.send_json(404, {"error": "Discussion not found."})
                        return True
                    if actor:
                        from server.bots import can_read_item
                        target_kind = "artifact" if artifact_comments else "practice"
                        if not can_read_item(conn, actor, target_kind, practice_id):
                            handler.send_json(404, {"error": "Discussion not found."})
                            return True
                    try:
                        reply_to = data.get("reply_to_id")
                        if reply_to is not None:
                            target = next((item for item in list_replies(conn, practice_id, artifact=bool(artifact_comments)) if item["id"] == reply_to), None)
                            if target is None:
                                raise ValueError("Comment not found in this discussion.")
                            if actor:
                                from server.bots import can_read_item
                                if not can_read_item(conn, actor, "reply", reply_to):
                                    raise ValueError("Comment not found in this discussion.")
                        item = create_reply(conn, profile, practice_id, data.get("body"), reply_to, actor, artifact=bool(artifact_comments))
                    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                        conn.rollback()
                        handler.send_json(400, {"error": str(exc)})
                        return True
                    from server.reactions import decorate_replies
                    decorate_replies(conn, [item], profile["id"], viewer_grouped=actor is None)
                    conn.commit()
                    handler.send_json(201, {"item": item})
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

        if path == "/api/me":
            if handler.command not in ("GET", "HEAD"):
                _method_not_allowed(handler, "GET, HEAD")
                return True
            path = "/api/profile"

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
                    handler.send_json(200, _profile_dto(conn, profile))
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
                        handler.send_json(200, _profile_dto(conn, updated))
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
            requested_id = path[len("/api/profile/"):]
            from server.profiles import get_group_profile
            profile = get_profile(conn, requested_id) if reader and reader["user_scope"] != "all" else get_group_profile(conn, requested_id)
            if profile:
                handler.send_json(200, _profile_dto(conn, profile))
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
