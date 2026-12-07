"""Best-effort metadata for a small allowlist of known URL providers."""
from __future__ import annotations

import json
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.parse import urlsplit

_GITHUB_REPO = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
_CACHE_SECONDS = 600
_MAX_RESPONSE = 32_768
_cache: dict[str, tuple[float, dict | None]] = {}
_lock = threading.Lock()


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _github_repo(url: str) -> tuple[str, str] | None:
    try:
        parsed = urlsplit(url)
        if (parsed.scheme.lower() != "https" or parsed.hostname != "github.com"
                or parsed.username or parsed.password or parsed.port not in (None, 443)):
            return None
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) < 2 or not all(_GITHUB_REPO.fullmatch(part) for part in parts[:2]):
            return None
        owner, repo = parts[:2]
        if repo.endswith(".git"):
            repo = repo[:-4]
        return (owner, repo) if repo else None
    except (ValueError, AttributeError):
        return None


def github_metadata(url: str) -> dict | None:
    """Return metadata only for github.com repository URLs; failure is non-fatal."""
    repo = _github_repo(url)
    if not repo:
        return None
    key = "/".join(repo)
    now = time.monotonic()
    with _lock:
        cached = _cache.get(key)
        if cached and cached[0] > now:
            return cached[1]
    request = Request(f"https://api.github.com/repos/{key}", headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "OpenPractices-link-preview",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    result = None
    try:
        with build_opener(_NoRedirect).open(request, timeout=2) as response:
            if response.status == 200:
                raw = response.read(_MAX_RESPONSE + 1)
                if len(raw) <= _MAX_RESPONSE:
                    data = json.loads(raw.decode("utf-8"))
                    name = data.get("full_name")
                    if isinstance(name, str) and len(name) <= 220:
                        result = {"title": name, "description": data.get("description") if isinstance(data.get("description"), str) else ""}
                        result["description"] = result["description"][:500]
    except (OSError, ValueError, URLError, HTTPError, json.JSONDecodeError):
        pass
    with _lock:
        _cache[key] = (now + _CACHE_SECONDS, result)
    return result


def handle_routes(handler, path: str, query: dict[str, list[str]]) -> bool:
    if path != "/api/preview":
        return False
    if handler.command not in ("GET", "HEAD"):
        handler.send_response(405)
        handler.send_header("Allow", "GET, HEAD")
        handler.end_headers()
        return True
    url = query.get("url", [""])[0]
    metadata = github_metadata(url) if len(url) <= 2048 else None
    handler.send_json(200, metadata or {})
    return True
