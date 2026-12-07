"""Serialize public Skills and Bundles to agent-ready Markdown."""
from __future__ import annotations

import json
import re

from server.content import destination


def _markdown_destination(value: str) -> str:
    """Escape Markdown punctuation without changing the URL destination."""
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").replace("\n", "%0A").replace("\r", "%0D")


def _markdown_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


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
        return f"[{_markdown_label(children)}]({_markdown_destination(url)})" if url else children
    if kind == "url-preview":
        url = destination(node.get("url"))
        label = node.get("title") or url
        return f"[{_markdown_label(str(label))}]({_markdown_destination(url)})" if url else ""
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
    if kind == "horizontalrule":
        return "---"
    if kind == "list":
        numbered = node.get("listType") in {"number", "ol"}
        start = node.get("start", 1)
        if not isinstance(start, int) or start < 1:
            start = 1
        return "\n".join(_list_item(child, f"{index + start - 1}. " if numbered else "- ") for index, child in enumerate(children, 1))
    if kind == "listitem":
        return "".join(_block(child) if child.get("type") not in {"text", "link", "autolink"} else _inline(child) for child in children).strip()
    return _inline(node).strip()


def _list_item(node: dict, marker: str) -> str:
    """Render a list item while keeping nested blocks on their own indented lines."""
    children = [child for child in node.get("children", []) if isinstance(child, dict)]
    inline_parts = []
    nested_parts = []
    for child in children:
        if child.get("type") == "list":
            nested_parts.append(child)
        elif child.get("type") in {"text", "link", "autolink", "tab", "linebreak"}:
            inline_parts.append(_inline(child))
        else:
            rendered = _block(child)
            if rendered:
                if inline_parts:
                    inline_parts.append("\n")
                inline_parts.append(rendered)
    first = marker + "".join(inline_parts).strip()
    nested = []
    for child in nested_parts:
        nested.extend("  " + line for line in _block(child).splitlines())
    return "\n".join([first, *nested]) if nested else first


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
