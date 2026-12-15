"""Public GitHub Skill and Bundle listings attached to contributor profiles."""
from __future__ import annotations

import base64
import json
import re
import sqlite3
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen  # urlopen kept as a compatibility patch seam


_ID = re.compile(r"^[0-9a-fA-F-]{36}$")
_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
_MAX_GITHUB_JSON_BYTES = 4 * 1024 * 1024
_EXAMPLES = {
    "skill": [
        {"name": "Anthropic Skills", "url": "https://github.com/anthropics/skills/tree/main/skills"},
        {"name": "Matt Pocock's Skills", "url": "https://github.com/mattpocock/skills"},
    ],
    "bundle": [
        {"name": "Awesome Copilot", "url": "https://github.com/github/awesome-copilot"},
        {"name": "Awesome Claude Skills", "url": "https://github.com/ComposioHQ/awesome-claude-skills"},
    ],
}


def parse_github_source(value: object) -> tuple[str, str, str, str, str]:
    """Validate a public GitHub repository/folder URL; preserve its exact URL."""
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError("Enter a public GitHub repository or folder URL.")
    value = value.strip()
    if value.startswith("github.com/"):
        value = "https://" + value
    parsed = urlsplit(value)
    parts = [unquote(part) for part in parsed.path.split("/") if part]
    if (parsed.scheme != "https" or parsed.hostname != "github.com" or parsed.username or parsed.password
            or parsed.port not in (None, 443) or len(parts) < 2 or parsed.query or parsed.fragment):
        raise ValueError("Enter a public GitHub repository or folder URL.")
    owner, repo = parts[:2]
    repo = repo.removesuffix(".git")
    if not _NAME.fullmatch(owner) or not _NAME.fullmatch(repo) or owner in (".", "..") or repo in (".", ".."):
        raise ValueError("Enter a public GitHub repository or folder URL.")
    folder = ""
    ref = ""
    if len(parts) > 2:
        if parts[2] not in ("tree", "blob") or len(parts) < 4:
            raise ValueError("Use a repository URL or a GitHub tree folder URL.")
        if parts[2] == "blob":
            if len(parts) < 5 or parts[-1] != "SKILL.md":
                raise ValueError("A GitHub file URL must point to SKILL.md.")
            ref, folder = parts[3], "/".join(parts[4:-1])
        elif parts[2] == "tree":
            ref = parts[3]
            folder = "/".join(parts[4:])
        else:
            raise ValueError("Use a repository URL, GitHub tree folder URL, or SKILL.md file URL.")
        if any(p in (".", "..") for p in parts[3:]) or any(not p or "/" in p or "\\" in p for p in parts[3:]):
            raise ValueError("Enter a valid GitHub folder URL.")
    return owner, repo, folder, ref, value.strip()


class SourceVerificationError(ValueError):
    """A public GitHub source cannot currently be verified."""


def _github_json(path: str):
    request = Request("https://api.github.com" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "OpenPractices/1",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with build_opener(_NoRedirect).open(request, timeout=4) as response:
            if urlsplit(response.geturl()).hostname != "api.github.com":
                raise SourceVerificationError("GitHub returned an unsafe redirect. Check the source URL and retry.")
            payload = response.read(_MAX_GITHUB_JSON_BYTES + 1)
            if len(payload) > _MAX_GITHUB_JSON_BYTES:
                raise SourceVerificationError("GitHub returned a response that is too large to verify safely.")
            return json.loads(payload.decode("utf-8"))
    except HTTPError as error:
        if error.code in (404, 410):
            raise SourceVerificationError("That repository or folder is missing or not publicly accessible.") from error
        if error.code in (401, 403):
            raise SourceVerificationError("That repository or folder is private or GitHub denied anonymous access.") from error
        raise SourceVerificationError("GitHub could not verify this source right now. Retry in a moment.") from error
    except (URLError, TimeoutError, OSError, ValueError, UnicodeError) as error:
        if isinstance(error, SourceVerificationError):
            raise
        raise SourceVerificationError("GitHub could not verify this source right now. Retry in a moment.") from error


class _NoRedirect(HTTPRedirectHandler):
    """GitHub API requests never need redirects; do not follow them off-host."""
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def _source_api_path(owner: str, repo: str, folder: str, ref: str, suffix: str = "") -> str:
    path = f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}/contents"
    if folder:
        path += "/" + quote(folder, safe="/")
    if suffix:
        path += "/" + quote(suffix, safe="")
    if ref:
        path += "?ref=" + quote(ref, safe="")
    return path


def verify_public_source(parsed: tuple[str, str, str, str, str], *, prefer_skill_file: bool = False) -> tuple[str, str, str, str, str]:
    """Verify the submitted repository/folder, resolving slash-bearing refs exactly."""
    owner, repo, folder, ref, _ = parsed
    source_parts = [unquote(part) for part in urlsplit(parsed[4]).path.split("/") if part]
    is_skill_file = len(source_parts) > 2 and source_parts[2] == "blob"
    candidates = [(folder, ref)]
    # GitHub refs may contain '/'. Prefer the ordinary first segment when that
    # exact folder exists, then grow the ref across folder segments as needed.
    parts = folder.split("/") if folder else []
    for index, part in enumerate(parts):
        if part:
            candidates.append(("/".join(parts[index + 1:]), ref + "/" + "/".join(parts[:index + 1])))
    missing = None
    for candidate_folder, candidate_ref in candidates:
        try:
            data = _github_json(_source_api_path(owner, repo, candidate_folder, candidate_ref, "SKILL.md" if is_skill_file else ""))
        except SourceVerificationError as error:
            if "missing or not publicly accessible" in str(error):
                missing = error
                continue
            raise
        if prefer_skill_file and isinstance(data, list) and not is_skill_file:
            if any(isinstance(entry, dict) and entry.get("name") == "SKILL.md" and entry.get("type") == "file"
                   for entry in data):
                path = (candidate_folder + "/" if candidate_folder else "") + "SKILL.md"
                # Root repository links follow the default branch, regardless of its name.
                file_ref = candidate_ref or "HEAD"
                url = f"https://github.com/{owner}/{repo}/blob/{quote(file_ref, safe='/')}/{quote(path, safe='/')}"
                return owner, repo, candidate_folder, file_ref, url
        if (is_skill_file and isinstance(data, dict) and data.get("type") == "file") or (not is_skill_file and isinstance(data, list)):
            return (owner, repo, candidate_folder, candidate_ref, parsed[4])
    if missing:
        raise missing
    raise SourceVerificationError("That GitHub URL must point to a public repository or folder.")


_HUMAN_DOCS = ("open-practices.md", "README.md", "AGENTS.md", "SKILL.md")


def read_public_documentation(owner: str, repo: str, folder: str, ref: str) -> tuple[str, str, str | None] | None:
    """Read the first available human-facing document from an anonymous public source."""
    for filename in _HUMAN_DOCS:
        try:
            data = _github_json(_source_api_path(owner, repo, folder, ref, filename))
        except SourceVerificationError as error:
            # Missing files are ordinary; private, inaccessible, and transient sources are not.
            if "missing or not publicly accessible" in str(error):
                continue
            return None
        if not isinstance(data, dict) or data.get("encoding") != "base64" or not isinstance(data.get("content"), str):
            continue
        try:
            raw = base64.b64decode(data["content"], validate=False).decode("utf-8", errors="replace")
        except (ValueError, UnicodeError):
            continue
        html_url = data.get("html_url")
        if not isinstance(html_url, str) or urlsplit(html_url).hostname != "github.com":
            html_url = None
        return filename, raw[:100_000], html_url
    return None


def read_skill_file(owner: str, repo: str, folder: str, ref: str) -> str | None:
    """Read SKILL.md from the selected source folder."""
    from server.skill_sources import _read_raw, _SkillFileMissing
    try:
        return _read_raw(owner, repo, ref or "HEAD", (folder.rstrip("/") + "/" if folder else "") + "SKILL.md")
    except _SkillFileMissing:
        return None


def _readme(owner: str, repo: str, folder: str, ref: str) -> str | None:
    # Compatibility reader; use the same anonymous, hostname-checked API reader.
    try:
        data = _github_json(_source_api_path(owner, repo, folder, ref, "README.md"))
    except SourceVerificationError:
        return None
    if not isinstance(data, dict) or data.get("encoding") != "base64" or not isinstance(data.get("content"), str):
        return None
    try:
        return base64.b64decode(data["content"], validate=False).decode("utf-8", errors="replace")[:4000]
    except (ValueError, UnicodeError):
        return None


def _listing(row) -> dict:
    owner, repo, folder, url = row["github_owner"], row["github_repo"], row["github_folder"], row["source_url"]
    profile_url = f"/#/profile/{row['profile_id']}"
    author = ({"type": "bot", "is_bot": True, "id": row["profile_id"], "profile_url": profile_url,
               "bot_id": row["actor_bot_id"], "display_name": row["bot_name"] or "Bot", "picture_url": row["bot_picture"],
               "owner": {"id": row["profile_id"], "display_name": row["owner_name"] or "Open Practices contributor",
                         "picture_url": row["owner_picture"], "profile_url": profile_url}}
              if row["actor_type"] == "bot" and row["actor_bot_id"] else
              {"type": "human", "is_bot": False, "id": row["profile_id"], "display_name": row["owner_name"] or "Open Practices contributor",
               "picture_url": row["owner_picture"], "profile_url": profile_url})
    return {
        "id": row["id"], "profileId": row["profile_id"], "category": row["category"],
        "name": row["name"], "sourceUrl": url, "githubOwner": owner,
        "githubRepo": repo, "githubFolder": folder,
        "readme": None,
        "createdAt": row["created_at"],
        "author": author,
    }


def list_profile_listings(conn: sqlite3.Connection, profile_id: str, category: str | None = None) -> list[dict]:
    from server.groups import member_ids, primary_id
    members = member_ids(conn, profile_id)
    sql = "SELECT l.*, p.display_name AS owner_name, p.picture_url AS owner_picture, b.name AS bot_name, b.picture_url AS bot_picture FROM github_listings l JOIN profiles p ON p.id=l.profile_id LEFT JOIN bots b ON b.id=l.actor_bot_id WHERE l.profile_id IN (" + ",".join("?" for _ in members) + ")"
    args: list[object] = list(members)
    if category in ("skill", "bundle"):
        sql += " AND l.category = ?"
        args.append(category)
    rows = conn.execute(sql + " ORDER BY l.created_at DESC, l.id", args).fetchall()
    # Preserve each source row for unlinking, while presenting an equivalent
    # repo/folder/category listing only once in the merged profile.
    result = []
    seen = set()
    for row in rows:
        # Migrated artifacts are canonical. Do not let the preserved source row
        # resurrect stale names, URLs, or deleted entries in legacy responses.
        artifact = conn.execute("SELECT 1 FROM artifacts WHERE id=?", (row["id"],)).fetchone()
        if artifact:
            continue
        key = (row["category"], row["github_owner"].lower(), row["github_repo"].lower(), row["github_ref"], row["github_folder"])
        if key in seen:
            continue
        seen.add(key)
        item = _listing(row)
        item["profileId"] = primary_id(conn, profile_id)
        result.append(item)
    artifact_rows = conn.execute(
        "SELECT a.*,p.display_name AS owner_name,p.picture_url AS owner_picture,b.name AS bot_name,b.picture_url AS bot_picture, "
        "ep.display_name AS editor_name,ep.picture_url AS editor_picture,eb.name AS editor_bot_name,eb.picture_url AS editor_bot_picture "
        "FROM artifacts a JOIN profiles p ON p.id=a.profile_id LEFT JOIN bots b ON b.id=a.actor_bot_id "
        "LEFT JOIN profiles ep ON ep.id=COALESCE(a.editor_profile_id,a.profile_id) LEFT JOIN bots eb ON eb.id=a.editor_bot_id "
        "WHERE a.profile_id IN (" + ",".join("?" for _ in members) + ") AND a.deleted_at IS NULL "
        "AND a.source_url IS NOT NULL " + ("AND a.category=? " if category in ("skill", "bundle") else "") + "ORDER BY a.created_at DESC,a.id",
        (*members, category) if category in ("skill", "bundle") else members,
    ).fetchall()
    for row in artifact_rows:
        author = {"type":"bot","is_bot":True,"id":row["profile_id"],"profile_url":f"/#/profile/{row['profile_id']}",
                  "bot_id":row["actor_bot_id"],"display_name":row["bot_name"] or "Bot","picture_url":row["bot_picture"],
                  "owner":{"id":row["profile_id"],"picture_url":row["owner_picture"],"display_name":row["owner_name"] or "Open Practices contributor","profile_url":f"/#/profile/{row['profile_id']}"}}
        if row["actor_type"] != "bot":
            author = {"type":"human","is_bot":False,"id":row["profile_id"],"display_name":row["owner_name"] or "Open Practices contributor","picture_url":row["owner_picture"],"profile_url":f"/#/profile/{row['profile_id']}"}
        item = {"id":row["id"],"profileId":primary_id(conn,profile_id),"category":row["category"],"name":row["title"],"title":row["title"],
                "sourceUrl":row["source_url"],"githubOwner":row["github_owner"],"githubRepo":row["github_repo"],
                "githubFolder":row["github_folder"],"slug":row["slug"],"description":row["description"],"readerDescription":row["reader_description"],
                "permalink":"/artifacts/"+row["id"],"instructions":row["instructions"],"readme":None,"createdAt":row["created_at"],
                "author":author}
        from server.artifacts import git_publication_fields
        git_fields=git_publication_fields(conn,row["id"])
        item.update(git_fields)
        if not git_fields["sourceAvailable"]:
            item["description"] = ""
            item["readerDescription"] = ""
        same_editor = (row["editor_actor_type"] == row["actor_type"] and
                       (row["editor_bot_id"] == row["actor_bot_id"] if row["editor_actor_type"] == "bot" else
                        (row["editor_profile_id"] or row["profile_id"]) == row["profile_id"]))
        if row["editor_actor_type"] and not same_editor:
            if row["editor_actor_type"] == "bot":
                item["editor"] = {"type":"bot","is_bot":True,"id":row["editor_profile_id"] or row["profile_id"],
                    "profile_url":f"/#/profile/{row['editor_profile_id'] or row['profile_id']}","bot_id":row["editor_bot_id"],
                    "display_name":row["editor_bot_name"] or "Bot","picture_url":row["editor_bot_picture"],
                    "owner":{"id":row["editor_profile_id"] or row["profile_id"],"picture_url":row["editor_picture"],"display_name":row["editor_name"] or row["owner_name"] or "Open Practices contributor","profile_url":f"/#/profile/{row['editor_profile_id'] or row['profile_id']}"}}
            else:
                item["editor"] = {"type":"human","is_bot":False,"id":row["editor_profile_id"] or row["profile_id"],
                    "display_name":row["editor_name"] or "Open Practices contributor","picture_url":row["editor_picture"],
                    "profile_url":f"/#/profile/{row['editor_profile_id'] or row['profile_id']}"}
        result.append(item)
    return result


def add_listing(conn: sqlite3.Connection, profile_id: str, category: object, source_url: object, name: object = None, actor=None, parsed_source=None) -> dict:
    if category not in ("skill", "bundle"):
        raise ValueError("Choose Skill or Bundle.")
    owner, repo, folder, ref, url = parsed_source or parse_github_source(source_url)
    if name is not None and (not isinstance(name, str) or len(name.strip()) > 100):
        raise ValueError("Name must be 100 characters or fewer.")
    label = name.strip() if isinstance(name, str) and name.strip() else f"{owner}/{repo}" + (f"/{folder}" if folder else "")
    listing_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO github_listings(id, profile_id, category, name, source_url, github_owner, github_repo, github_folder, github_ref, actor_type, actor_bot_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (listing_id, profile_id, category, label, url, owner, repo, folder, ref,
         "bot" if actor and actor.get("actor_type") == "bot" else "human", actor.get("bot_id") if actor and actor.get("actor_type") == "bot" else None),
    )
    row = conn.execute("SELECT l.*, p.display_name AS owner_name, p.picture_url AS owner_picture, b.name AS bot_name, b.picture_url AS bot_picture FROM github_listings l JOIN profiles p ON p.id=l.profile_id LEFT JOIN bots b ON b.id=l.actor_bot_id WHERE l.id = ?", (listing_id,)).fetchone()
    return _listing(row)


def delete_listing(conn: sqlite3.Connection, profile_id: str, listing_id: str, *, grouped=True) -> bool:
    from server.groups import member_ids
    members = member_ids(conn, profile_id) if grouped else [profile_id]
    if conn.execute("SELECT 1 FROM git_source_items WHERE artifact_id=?", (listing_id,)).fetchone():
        return False
    artifact = conn.execute("SELECT id FROM artifacts WHERE id=? AND profile_id IN (" + ",".join("?" for _ in members) + ") AND deleted_at IS NULL", (listing_id, *members)).fetchone()
    if artifact:
        from datetime import datetime, timezone
        conn.execute("UPDATE artifacts SET deleted_at=?,instructions='',description='',reader_description='',slug='!deleted-' || id WHERE id=?", (datetime.now(timezone.utc).isoformat(), listing_id))
    cursor = conn.execute("DELETE FROM github_listings WHERE id = ? AND profile_id IN (" + ",".join("?" for _ in members) + ")", (listing_id, *members))
    return cursor.rowcount > 0 or bool(artifact)


def get_listing_readme(conn: sqlite3.Connection, listing_id: str) -> str | None:
    row = conn.execute("""SELECT l.id, a.id AS artifact_id, a.deleted_at AS artifact_deleted_at,
                          a.source_url AS artifact_source_url,
                          COALESCE(a.github_owner,l.github_owner) AS github_owner,
                          COALESCE(a.github_repo,l.github_repo) AS github_repo,
                          COALESCE(a.github_folder,l.github_folder) AS github_folder,
                          COALESCE(a.github_ref,l.github_ref) AS github_ref
                       FROM github_listings l LEFT JOIN artifacts a ON a.id=l.id WHERE l.id=?""", (listing_id,)).fetchone()
    if row is None:
        return None
    if row["artifact_id"] and row["artifact_deleted_at"]:
        return None
    if row["artifact_id"] and not row["artifact_source_url"]:
        return None
    return _readme(row["github_owner"], row["github_repo"], row["github_folder"], row["github_ref"])


def _send(handler, status: int, data: dict) -> None:
    handler.send_json(status, data)


def _same_origin(handler) -> bool:
    origin = handler.headers.get("Origin")
    host = handler.headers.get("Host", "")
    proto = handler.headers.get("X-Forwarded-Proto", "http").split(",", 1)[0].strip()
    if origin:
        return origin == f"{proto}://{host}" or (origin == "null" and handler.headers.get("Sec-Fetch-Site") == "same-origin")
    return handler.headers.get("Sec-Fetch-Site") in ("same-origin", "none")


def handle_routes(handler, conn: sqlite3.Connection, path: str, query: dict) -> bool:
    """Handle listing API routes. Returns false when path is not a listing route."""
    profile_match = re.fullmatch(r"/api/profile/([^/]+)/listings", path)
    readme_match = re.fullmatch(r"/api/listings/([^/]+)/readme", path)
    listing_match = re.fullmatch(r"/api/listings/([^/]+)", path)
    if not profile_match and path != "/api/listings" and not listing_match and not readme_match:
        return False
    from server import google_login
    from server.profiles import ensure_profile
    if profile_match:
        if handler.command not in ("GET", "HEAD"):
            _send(handler, 405, {"error": "Method not allowed."}); return True
        category = query.get("category", [None])[0] if isinstance(query, dict) else None
        if category is not None and category not in ("skill", "bundle"):
            _send(handler, 400, {"error": "Unknown listing category."}); return True
        _send(handler, 200, {"items": list_profile_listings(conn, profile_match.group(1), category), "examples": _EXAMPLES})
        return True
    if readme_match:
        if handler.command not in ("GET", "HEAD"):
            _send(handler, 405, {"error": "Method not allowed."}); return True
        if not _ID.fullmatch(readme_match.group(1)):
            _send(handler, 404, {"error": "Listing not found."}); return True
        readme = get_listing_readme(conn, readme_match.group(1))
        if readme is None:
            _send(handler, 404, {"error": "README not found."})
        else:
            _send(handler, 200, {"readme": readme})
        return True
    if handler.command not in ("POST", "DELETE"):
        _send(handler, 405, {"error": "Method not allowed."}); return True
    if not handler.headers.get("Authorization") and not _same_origin(handler):
        _send(handler, 403, {"error": "Requests must come from this site."}); return True
    payload = None
    if handler.command == "POST" and path == "/api/listings":
        from server.api import _body
        try:
            payload = _body(handler)
        except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
            conn.rollback(); _send(handler, 400, {"error": str(exc)}); return True
    authorization = handler.headers.get("Authorization", "")
    actor = None
    if authorization:
        if not authorization.lower().startswith("bearer "):
            _send(handler, 401, {"error": "Access token is invalid, expired, or revoked."}); return True
        from server.bots import resolve_token
        actor = resolve_token(conn, authorization[7:].strip())
        if not actor:
            _send(handler, 401, {"error": "Access token is invalid, expired, or revoked."}); return True
        if actor["tier"] == "read-only":
            _send(handler, 403, {"error": "This access token is read-only."}); return True
        from server.profiles import get_profile
        profile = get_profile(conn, actor["profile_id"])
    else:
        subject = google_login.session_owner(handler)
        if not subject:
            _send(handler, 401, {"error": "Sign in to manage listings."}); return True
        profile = ensure_profile(conn, subject)
    from server.groups import primary_id
    primary_profile_id = profile["id"] if actor else primary_id(conn, profile["id"])
    parsed_source = None
    if handler.command == "POST" and path == "/api/listings":
        try:
            # Authenticate first, then release any identity/token read transaction
            # before anonymous GitHub calls.
            if conn.in_transaction:
                conn.commit()
            parsed_source = verify_public_source(parse_github_source(payload.get("sourceUrl")), prefer_skill_file=payload.get("category") == "skill")
        except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
            _send(handler, 400, {"error": str(exc)}); return True
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    if handler.command == "POST" and path == "/api/listings":
        try:
            item = add_listing(conn, primary_profile_id, payload.get("category"), payload.get("sourceUrl"), payload.get("name"), actor, parsed_source)
            conn.commit()
            _send(handler, 201, {"item": item})
        except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
            conn.rollback(); _send(handler, 400, {"error": str(exc)})
        return True
    if handler.command == "DELETE" and listing_match:
        listing_id = listing_match.group(1)
        if not _ID.fullmatch(listing_id) or not delete_listing(conn, profile["id"], listing_id, grouped=not actor):
            _send(handler, 404, {"error": "Listing not found."})
        else:
            conn.commit(); _send(handler, 200, {"deleted": True})
        return True
    _send(handler, 405, {"error": "Method not allowed."})
    return True
