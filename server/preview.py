"""Best-effort metadata for a small allowlist of known URL providers."""
from __future__ import annotations

import json
import http.client
import ipaddress
import queue
import re
import socket
import ssl
import threading
import time
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.parse import urljoin, urlsplit

_GITHUB_REPO = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
_CACHE_SECONDS = 600
_MAX_RESPONSE = 32_768
_MAX_CACHE_ENTRIES = 256
_FETCH_TIMEOUT = 2
_FETCH_BUDGET = 3
_PREVIEW_SLOTS = threading.BoundedSemaphore(6)
_DNS_SLOTS = threading.BoundedSemaphore(6)
_IPV6_TRANSITION_NETWORKS = tuple(ipaddress.ip_network(value) for value in (
    "2001::/32", "2002::/16", "64:ff9b::/96", "::ffff:0:0/96",
))
_cache: dict[str, tuple[float, dict | None]] = {}
_site_cache: dict[str, tuple[float, dict | None]] = {}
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
        if len(_cache) > _MAX_CACHE_ENTRIES:
            _cache.pop(next(iter(_cache)))
    return result


class _MetadataParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.values: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "meta":
            return
        attrs = {key.lower(): value for key, value in attrs if key and value is not None}
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        if key in ("og:image", "og:title", "og:description", "twitter:image", "twitter:title", "twitter:description"):
            self.values.setdefault(key, attrs.get("content", "")[:2048])


def _site_url(url: str) -> tuple[str, str] | None:
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if (parsed.scheme.lower() != "https" or not host or parsed.username or parsed.password
                or parsed.port not in (None, 443) or "\\" in parsed.netloc):
            return None
        # Reject malformed/IP-literal hosts; normal public DNS names only.
        if host.endswith(".") or not re.fullmatch(r"(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(?:\.(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?))*", host):
            return None
        try:
            ipaddress.ip_address(host)
            return None
        except ValueError:
            pass
        return host, (parsed.path or "/") + (("?" + parsed.query) if parsed.query else "")
    except (ValueError, AttributeError):
        return None


def _public_addresses(host: str) -> list[str]:
    if not _DNS_SLOTS.acquire(blocking=False):
        raise ValueError("DNS lookup capacity exhausted")
    result = queue.Queue(maxsize=1)
    def lookup():
        try:
            result.put((True, socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))
        except OSError as exc:
            result.put((False, exc))
        finally:
            _DNS_SLOTS.release()
    threading.Thread(target=lookup, daemon=True).start()
    try:
        success, records = result.get(timeout=1)
    except queue.Empty as exc:
        raise ValueError("DNS lookup timed out") from exc
    if not success:
        raise records
    addresses = []
    for record in records:
        address = record[4][0]
        ip = ipaddress.ip_address(address)
        if not ip.is_global or ip.is_multicast or any(ip.version == 6 and ip in network for network in _IPV6_TRANSITION_NETWORKS):
            raise ValueError("non-public address")
        if address not in addresses:
            addresses.append(address)
    if not addresses:
        raise ValueError("no addresses")
    return addresses


def _valid_image_url(image: str) -> bool:
    target = _site_url(image)
    if target is None:
        return False
    try:
        _public_addresses(target[0])
        return True
    except (ValueError, OSError):
        return False


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, address: str):
        super().__init__(host, 443, timeout=_FETCH_TIMEOUT, context=ssl.create_default_context())
        self._address = address

    def connect(self):
        raw = socket.create_connection((self._address, 443), self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def site_metadata(url: str) -> dict | None:
    """Fetch public HTTPS page metadata with DNS pinning and strict resource bounds."""
    target = _site_url(url)
    if not target:
        return None
    host, path = target
    now = time.monotonic()
    with _lock:
        cached = _site_cache.get(url)
        if cached and cached[0] > now:
            return cached[1]
    result = None
    try:
        addresses = _public_addresses(host)
        deadline = time.monotonic() + _FETCH_BUDGET
        # Try only addresses returned by this validation pass; no redirects are followed.
        for address in addresses:
            if time.monotonic() >= deadline:
                break
            conn = _PinnedHTTPSConnection(host, address)
            try:
                conn.timeout = min(_FETCH_TIMEOUT, max(0.1, deadline - time.monotonic()))
                conn.request("GET", path, headers={"Host": host, "User-Agent": "OpenPractices-link-preview", "Accept": "text/html"})
                response = conn.getresponse()
                content_type = response.getheader("Content-Type", "").lower().split(";", 1)[0].strip()
                if response.status != 200:
                    break
                if content_type.startswith("image/") and content_type in {
                    "image/jpeg", "image/png", "image/gif", "image/webp", "image/avif", "image/svg+xml", "image/bmp",
                }:
                    result = {"image": url}
                    break
                if content_type != "text/html" and content_type != "application/xhtml+xml":
                    break
                chunks = []
                remaining = _MAX_RESPONSE
                while remaining:
                    timeout = deadline - time.monotonic()
                    if timeout <= 0:
                        break
                    conn.sock.settimeout(timeout)
                    chunk = response.read1(min(4096, remaining))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    remaining -= len(chunk)
                raw = b"".join(chunks)
                charset = "utf-8"
                match = re.search(r"charset\s*=\s*[\"']?([\w.-]+)", response.getheader("Content-Type", ""), re.I)
                if match:
                    charset = match.group(1)
                parser = _MetadataParser()
                parser.feed(raw.decode(charset, errors="replace"))
                image = parser.values.get("og:image") or parser.values.get("twitter:image")
                if image:
                    image = urljoin(url, image)
                    if _valid_image_url(image):
                        result = {"image": image}
                        for field, names in (("title", ("og:title", "twitter:title")), ("description", ("og:description", "twitter:description"))):
                            value = next((parser.values.get(name) for name in names if parser.values.get(name)), "")
                            if value:
                                result[field] = value[:500]
                break
            except (OSError, http.client.HTTPException, ssl.SSLError):
                continue
            finally:
                conn.close()
    except (OSError, ValueError, UnicodeError, LookupError, http.client.HTTPException, ssl.SSLError):
        pass
    with _lock:
        _site_cache[url] = (now + _CACHE_SECONDS, result)
        if len(_site_cache) > _MAX_CACHE_ENTRIES:
            _site_cache.pop(next(iter(_site_cache)))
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
    if not _PREVIEW_SLOTS.acquire(blocking=False):
        handler.send_json(200, {})
        return True
    try:
        metadata = github_metadata(url) if len(url) <= 2048 else None
        site = site_metadata(url) if len(url) <= 2048 else None
    finally:
        _PREVIEW_SLOTS.release()
    combined = {**(site or {}), **(metadata or {})}
    handler.send_json(200, combined)
    return True
