"""Read display text and resource references from a published Lexical snapshot."""
from __future__ import annotations

import re
from urllib.parse import urlsplit


def destination(value):
    """Match HTTP URLs without conflating paths, query strings or fragments."""
    if not isinstance(value, str):
        return None
    try:
        url = urlsplit(value)
        if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password:
            return None
        hostname = url.hostname.lower()
        if ":" in hostname:
            hostname = f"[{hostname}]"
        port = url.port
        if port is not None and (url.scheme, port) not in {("http", 80), ("https", 443)}:
            hostname += f":{port}"
        return url._replace(netloc=hostname, path=url.path or "/").geturl()
    except ValueError:
        return None


def read_content(body):
    """Return public text, ordered source URLs and displayed image references."""
    links = {}
    images = {}

    def add_link(value):
        if destination(value):
            links.setdefault(value, None)

    def visit(node, detect_links=True):
        if not isinstance(node, dict):
            return ""
        kind = node.get("type")
        if kind == "url-gallery":
            return ""
        if kind == "text":
            value = node.get("text", "")
            if not detect_links:
                return value
            for match in re.finditer(r"https?://[^\s<>]+", value):
                add_link(match.group().rstrip(".,;!"))
            return value
        if kind == "linebreak":
            return "\n"
        if kind == "tab":
            return "\t"
        if kind == "image":
            src = node.get("src")
            if isinstance(src, str):
                images.setdefault(src, None)
            return node.get("altText") or ""
        if kind in {"link", "autolink", "url-preview"}:
            add_link(node.get("url"))
        if kind == "url-preview":
            return node.get("title") or node.get("url", "")
        separator = "\n" if kind in {"root", "list"} else ""
        return separator.join(visit(child, detect_links and kind not in {"link", "autolink"}) for child in node.get("children", []) if isinstance(child, dict) and child.get("type") != "url-gallery")

    text = visit(body.get("root")) if isinstance(body, dict) else ""
    return {"text": text, "source_urls": list(links), "image_references": list(images)}
