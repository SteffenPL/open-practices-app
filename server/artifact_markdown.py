"""Serialize public Skills and Bundles to agent-ready Markdown."""
from __future__ import annotations

import json
import re

from server.content import destination


def _inline(node: dict) -> str:
    kind = node.get("type")
    if kind == "text":
        value = str(node.get("text", ""))
        fmt = node.get("format", 0)
        if isinstance(fmt, int):
            for bit, before, after in ((16, "`", "`"), (1, "**", "**"), (2, "*", "*"), (4, "~~", "~~"), (8, "<u>", "</u>")):
                if fmt & bit:
                    value = before + value + after
        return value
    if kind in {"linebreak", "tab"}:
        return "\n" if kind == "linebreak" else "\t"
    if kind in {"url-gallery", "image"}:
        return ""
    children = "".join(_inline(child) for child in node.get("children", []) if isinstance(child, dict))
    if kind in {"link", "autolink"}:
        raw_url = node.get("url")
        url = destination(raw_url) or (raw_url if isinstance(raw_url, str) and re.fullmatch(r"/artifacts/[0-9a-fA-F-]{36}", raw_url) else None)
        return f"[{children}]({url})" if url else children
    if kind == "url-preview":
        url = destination(node.get("url"))
        label = node.get("title") or url
        return f"[{label}]({url})" if url else ""
    return children


def _block(node: dict) -> str:
    kind = node.get("type")
    children = [child for child in node.get("children", []) if isinstance(child, dict)]
    if kind == "root":
        return "\n\n".join(filter(None, (_block(child) for child in children)))
    if kind == "paragraph":
        return _inline(node).strip()
    if kind == "heading":
        level = {"h1": 1, "h2": 2, "h3": 3}.get(node.get("tag"), 2)
        return f"{'#' * level} {_inline(node).strip()}"
    if kind == "quote":
        return "\n".join("> " + line for line in _inline(node).strip().splitlines())
    if kind == "code":
        code = "".join(_inline(child) for child in children).strip("\n")
        fence = "```"
        while fence in code:
            fence += "`"
        return f"{fence}\n{code}\n{fence}"
    if kind == "list":
        numbered = node.get("listType") in {"number", "ol"}
        lines = []
        for index, child in enumerate(children, 1):
            marker = f"{index}. " if numbered else "- "
            lines.append(marker + _block(child).replace("\n", "\n  "))
        return "\n".join(lines)
    if kind == "listitem":
        return "".join(_block(child) if child.get("type") not in {"text", "link", "autolink"} else _inline(child) for child in children).strip()
    return _inline(node).strip()


def instructions_markdown(serialized: str) -> str:
    try:
        document = json.loads(serialized)
    except (TypeError, ValueError):
        return ""
    root = document.get("root") if isinstance(document, dict) else None
    return _block(root) if isinstance(root, dict) else ""


def _frontmatter_string(value: str) -> str:
    # JSON double quoted strings are also valid YAML scalars, including strings
    # containing colons, quotes, newlines, or YAML syntax characters.
    return json.dumps(value, ensure_ascii=False)


def artifact_markdown(row: dict) -> str:
    body = instructions_markdown(row.get("instructions", ""))
    if row.get("source_url"):
        result = f"Use this exact GitHub source for the current version: {row['source_url']}\n"
        if body:
            result += "\n## Fallback instructions\n\n" + body
        return result
    if row.get("category") == "skill":
        description = row.get("description") or row.get("title") or "Instructions for an agent."
        return ("---\n"
                f"name: {_frontmatter_string(row.get('slug') or 'artifact')}\n"
                f"description: {_frontmatter_string(description)}\n"
                "---\n\n"
                f"{body}\n")
    return body + ("\n" if body else "")


def collection_markdown(resolved: dict) -> str:
    title = resolved["profile"]["display_name"] or "Contributor"
    heading = f"# {title}’s {resolved['collection'].title()}"
    items = [heading]
    for row in resolved["rows"]:
        path = f"/u/{resolved['profile']['id']}/{resolved['collection']}/{row['current_slug']}"
        items.append(f"- [{row['title']}]({path}) — /artifacts/{row['id']}")
    return "\n\n".join(items) + "\n"
