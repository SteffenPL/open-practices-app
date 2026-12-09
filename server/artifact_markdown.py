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
        return _render_list(node, 0, start)
    if kind == "listitem":
        return "".join(_block(child) if child.get("type") not in {"text", "link", "autolink"} else _inline(child) for child in children).strip()
    return _inline(node).strip()


def _render_list(node: dict, indent: int, start: int | None = None) -> str:
    children = [child for child in node.get("children", []) if isinstance(child, dict)]
    numbered = node.get("listType") in {"number", "ol"}
    initial = start if start is not None else node.get("start", 1)
    if not isinstance(initial, int) or initial < 1:
        initial = 1
    lines = []
    item_index = 0
    previous_marker_length = 0
    for child in children:
        body, nested_parts = _list_item(child)
        if nested_parts and not body:
            nested_indent = indent + previous_marker_length
            for nested in nested_parts:
                attached = _render_list(nested, nested_indent)
                if attached:
                    if lines:
                        lines[-1] += "\n" + attached
                    else:
                        lines.append(attached)
            continue
        if not body:
            continue
        marker = f"{item_index + initial}. " if numbered else "- "
        continuation_indent = " " * (indent + len(marker))
        body_lines = body.splitlines()
        rendered_lines = [" " * indent + marker + body_lines[0]]
        rendered_lines.extend(continuation_indent + line if line else "" for line in body_lines[1:])
        if nested_parts:
            nested_text = "\n".join(filter(None, (_render_list(nested, indent + len(marker)) for nested in nested_parts)))
            if nested_text:
                rendered_lines.extend(nested_text.splitlines())
        lines.append("\n".join(rendered_lines))
        item_index += 1
        previous_marker_length = len(marker)
    return "\n".join(lines)


def _list_item(node: dict) -> tuple[str, list[dict]]:
    """Collect a list item's blocks and nested lists without rendering descendants."""
    children = [child for child in node.get("children", []) if isinstance(child, dict)]
    blocks = []
    inline_parts = []
    nested_parts = []
    for child in children:
        if child.get("type") == "list":
            if inline_parts:
                blocks.append("".join(inline_parts).strip())
                inline_parts.clear()
            nested_parts.append(child)
        elif child.get("type") in {"text", "link", "autolink", "tab", "linebreak"}:
            inline_parts.append(_inline(child))
        else:
            rendered = _block(child)
            if rendered:
                if inline_parts:
                    blocks.append("".join(inline_parts).strip())
                    inline_parts.clear()
                blocks.append(rendered)
    if inline_parts:
        blocks.append("".join(inline_parts).strip())
    return "\n\n".join(block for block in blocks if block), nested_parts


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
        instructions_url = row.get("instructions_url")
        result = f"Use this exact GitHub source for the current version: {row['source_url']}\n"
        if instructions_url:
            result += f"Read the Skill instructions: {instructions_url}\n"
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


def skill_instructions_markdown(row: dict) -> str | None:
    """Return a source Skill.md when available, otherwise authored instructions."""
    if row.get("source_url"):
        from server.listings import read_skill_file
        upstream = read_skill_file(row["github_owner"], row["github_repo"], row["github_folder"], row["github_ref"])
        if upstream is not None:
            return upstream
        row = {**row, "source_url": None}
    return artifact_markdown(row) if row.get("instructions") else None


def collection_markdown(resolved: dict) -> str:
    title = resolved["profile"]["display_name"] or "Contributor"
    heading = f"# {title}’s {resolved['collection'].title()}"
    items = [heading]
    for row in resolved["rows"]:
        path = f"/u/{resolved['profile']['id']}/{resolved['collection']}/{row['current_slug']}"
        items.append(f"- [{row['title']}]({path}) — /artifacts/{row['id']}")
    return "\n\n".join(items) + "\n"
