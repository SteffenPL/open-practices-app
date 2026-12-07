"""Public lookup for immutable artifact citations and their current labels."""
from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit

from server.public_artifacts import resolve_public_artifact, share_labeled_artifact, share_labeled_artifacts
from server.groups import member_ids, primary_id

_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$")
_ARTIFACT = re.compile(r"^/artifacts/([0-9a-fA-F-]{36})$")
_CITATION_TITLE = "open-practices:artifact-citation"
_GENERATED_LABEL = re.compile(r"^@[A-Za-z0-9_-]+/(?:skills|bundles)/[a-z0-9-]+$", re.IGNORECASE)


def _dto(row):
    path = row["share_path"].lstrip("/")
    if path.startswith("u/"):
        path = path[2:]
    return {
        "id": row["id"],
        "title": row["title"],
        "category": row["category"],
        "label": "@" + path,
        "permalink": "/artifacts/" + row["id"],
    }


def _artifact_for_path(conn, path: str):
    match = _ARTIFACT.fullmatch(path)
    if match:
        resolved = resolve_public_artifact(conn, path)
        return resolved.get("artifact") if resolved and resolved.get("type") == "detail" else None
    resolved = resolve_public_artifact(conn, path)
    return resolved.get("artifact") if resolved and resolved.get("type") == "detail" else None


def _search(conn, value: str):
    parts = value.split("/")
    if len(parts) != 3 or parts[1] not in ("skills", "bundles"):
        return []
    identity, collection, prefix = parts
    if _UUID.fullmatch(identity):
        profile_id = identity
    else:
        row = conn.execute("SELECT profile_id FROM github_account_claims WHERE github_login=? COLLATE NOCASE", (identity,)).fetchone()
        if row is None:
            return []
        profile_id = row[0]
    current_primary = primary_id(conn, profile_id)
    members = member_ids(conn, current_primary)
    marks = ",".join("?" for _ in members)
    category = "skill" if collection == "skills" else "bundle"
    rows = conn.execute(
        f"SELECT a.*, p.display_name FROM artifacts a JOIN profiles p ON p.id=a.profile_id WHERE a.profile_id IN ({marks}) AND a.category=? AND a.deleted_at IS NULL ORDER BY a.created_at, a.id",
        (*members, category),
    ).fetchall()
    labeled_rows = share_labeled_artifacts(conn, rows)
    result = []
    for row in rows:
        labeled = labeled_rows[row["id"]]
        # Match the suffix typed by the author against its current readable address.
        if labeled["share_path"].rsplit("/", 1)[-1].lower().startswith(prefix.lower()):
            result.append(_dto(labeled))
    return result[:8]


def _resolve(conn, value: str, handler):
    parsed = urlsplit(value)
    path = unquote(parsed.path)
    if parsed.netloc:
        request_host = str(handler.headers.get("Host", ""))
        forwarded_scheme = str(handler.headers.get("X-Forwarded-Proto", "http")).split(",", 1)[0].strip().lower()
        try:
            request_authority = urlsplit("//" + request_host)
            request_port = request_authority.port or (443 if forwarded_scheme == "https" else 80)
            pasted_port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
        except ValueError:
            return None
        if (not request_host or (parsed.hostname or "").lower() != (request_authority.hostname or "").lower()
                or parsed.scheme.lower() != forwarded_scheme or pasted_port != request_port):
            return None
    artifact = _artifact_for_path(conn, path)
    return _dto(artifact) if artifact else None


def _by_ids(conn, value: str):
    ids = list(dict.fromkeys(part for part in value.split(",") if _UUID.fullmatch(part)))[:100]
    if not ids:
        return []
    result = []
    for artifact_id in ids:
        artifact = _artifact_for_path(conn, "/artifacts/" + artifact_id)
        if artifact:
            result.append(_dto(artifact))
    return result


def handle_route(handler, conn, path: str, query) -> bool:
    if path != "/api/artifact-citations":
        return False
    if handler.command not in ("GET", "HEAD"):
        handler.send_response(405)
        handler.send_header("Allow", "GET, HEAD")
        handler.end_headers()
        return True
    if "search" in query:
        handler.send_json(200, {"items": _search(conn, query["search"][0])})
    elif "url" in query:
        item = _resolve(conn, query["url"][0], handler)
        handler.send_json(200, {"item": item})
    else:
        handler.send_json(200, {"items": _by_ids(conn, query.get("ids", [""])[0])})
    return True


def citations_for_body(conn, body):
    """Resolve artifact references in a serialized Lexical document for agent context."""
    ids: set[str] = set()
    def visit(node):
        if isinstance(node, dict):
            if node.get("type") == "link" and node.get("title") == _CITATION_TITLE and isinstance(node.get("url"), str):
                parsed = urlsplit(node["url"])
                match = _ARTIFACT.fullmatch(parsed.path) if not parsed.netloc else None
                children = node.get("children")
                label = "".join(child.get("text", "") for child in children if isinstance(child, dict) and child.get("type") == "text") if isinstance(children, list) else ""
                if match and _GENERATED_LABEL.fullmatch(label):
                    ids.add(match.group(1))
            for child in node.values():
                visit(child)
        elif isinstance(node, list):
            for child in node:
                visit(child)
    visit(body)
    return _by_ids(conn, ",".join(sorted(ids)))


def refresh_generated_citation_labels(body, citations):
    """Refresh marked generated link text for machine-readable Practice context."""
    current = {item["id"]: item["label"] for item in citations}
    def visit(node):
        if isinstance(node, dict):
            if node.get("type") == "link" and node.get("title") == _CITATION_TITLE:
                parsed = urlsplit(node.get("url", ""))
                match = _ARTIFACT.fullmatch(parsed.path) if not parsed.netloc else None
                children = node.get("children")
                if match and isinstance(children, list) and children and all(isinstance(child, dict) and child.get("type") == "text" for child in children):
                    label = "".join(child.get("text", "") for child in children)
                    if _GENERATED_LABEL.fullmatch(label) and match.group(1) in current:
                        children[0]["text"] = current[match.group(1)]
                        del children[1:]
            for child in node.values():
                visit(child)
        elif isinstance(node, list):
            for child in node:
                visit(child)
    visit(body)
