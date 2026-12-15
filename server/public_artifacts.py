"""Signed-out HTML pages for maintained Skill and Bundle artifacts."""
from __future__ import annotations

import html
import json
import re
import sqlite3
from datetime import datetime, timezone
from urllib.parse import parse_qs, quote, urljoin, urlsplit

from server.groups import member_ids
from server.content import destination, read_content
from server.listings import read_public_documentation

_UUID = re.compile(r"^[0-9a-fA-F-]{36}$")
_COLLECTION = re.compile(r"^/u/([^/]+)/(skills|bundles)(?:/([^/]+))?$")
_PERMALINK = re.compile(r"^/artifacts/([^/]+)$")
_ARTIFACT_DESTINATION = re.compile(r"^/artifacts/[0-9a-fA-F-]{36}$")


def _escape(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _is_skill_file_url(value: str | None) -> bool:
    try:
        source = urlsplit(value or "")
    except ValueError:
        return False
    parts = source.path.split("/")
    return (source.scheme == "https" and source.hostname == "github.com"
            and len(parts) >= 6 and parts[3] == "blob" and parts[-1] == "SKILL.md"
            and not source.query and not source.fragment)


def _avatar_color(name: str) -> str:
    value = 0
    for character in name:
        value = (31 * value + ord(character)) & 0xFFFFFFFF
    shade = 64 + value % 51
    return f"#{shade:02x}{shade:02x}{shade:02x}"


def _avatar(name: str, picture_url: str | None, *, bot: bool = False, owner_name: str = "",
            owner_picture: str | None = None) -> str:
    label = name or ("Bot" if bot else "Open Practices contributor")
    color = _avatar_color(label) if bot else ""
    avatar_class = "artifact-avatar artifact-avatar-bot" if bot else "artifact-avatar"
    initial = _escape(label[:1].upper())
    fallback_style = f' style="background-color:{color}"' if bot else ""
    fallback = f'<span class="{avatar_class}" aria-hidden="true"{fallback_style}>{initial}</span>'
    image_marker = " data-avatar-image" if bot else ""
    image = (f'<img class="{avatar_class} artifact-avatar-image" src="{_escape(picture_url)}" alt=""{image_marker}>'
             if picture_url else "")
    if not bot:
        return image or fallback
    owner_label = owner_name or "Open Practices contributor"
    owner_initial = _escape(owner_label[:1].upper())
    owner_fallback = f'<span class="artifact-owner-avatar-fallback" aria-hidden="true">{owner_initial}</span>'
    owner_image = (f'<img class="artifact-owner-avatar-image" src="{_escape(owner_picture)}" alt="" data-avatar-image>'
                   if owner_picture else "")
    owner_avatar = f'<span class="artifact-bot-owner-avatar" aria-hidden="true">{owner_fallback}{owner_image}</span>'
    return f'<span class="artifact-bot-avatar">{fallback}{image}{owner_avatar}</span>'


def _time_label(value: object) -> str:
    raw = str(value or "")
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        parsed = parsed.astimezone(timezone.utc)
        hour = parsed.hour % 12 or 12
        return f"{parsed:%Y-%m-%d} {hour}:{parsed:%M} {'AM' if parsed.hour < 12 else 'PM'}"
    except (TypeError, ValueError):
        return raw


def _editor_icon(name: str, profile_id: str, picture_url: str | None = None, *, bot: bool = False,
                 owner_name: str = "", owner_picture: str | None = None) -> str:
    if not name:
        return ""
    avatar = _avatar(name, picture_url, bot=bot, owner_name=owner_name, owner_picture=owner_picture)
    return (f'<a class="artifact-editor-icon" href="/#/profile/{_escape(profile_id)}" '
            f'aria-label="Edited by {_escape(name)}" title="Edited by {_escape(name)}">{avatar}</a>')


def _attribution(author: str, profile_id: str, published_at: object, picture_url: str | None = None, *,
                 bot: bool = False, owner_name: str = "", owner_picture: str | None = None,
                 editor: str = "", editor_profile_id: str = "", editor_picture: str | None = None,
                 editor_bot: bool = False, editor_owner: str = "", editor_owner_picture: str | None = None,
                 kind: str = "", permalink: str = "") -> str:
    author_label = author or ("Bot" if bot else "Open Practices contributor")
    avatar = _avatar(author_label, picture_url, bot=bot, owner_name=owner_name, owner_picture=owner_picture)
    owner_label = owner_name or "Open Practices contributor"
    accessible_label = f"{author_label} by {owner_label}" if bot else author_label
    author_link = f'<a class="artifact-actor" href="/#/profile/{_escape(profile_id)}" aria-label="{_escape(accessible_label)}" title="{_escape(accessible_label)}">{_escape(author_label)}</a>'
    owner_text = f'<span class="artifact-bot-marker">(by <a href="/#/profile/{_escape(profile_id)}">{_escape(owner_label)}</a>)</span>' if bot else ""
    edited = _editor_icon(editor, editor_profile_id or profile_id, editor_picture, bot=editor_bot,
                          owner_name=editor_owner, owner_picture=editor_owner_picture)
    label = {"practice": "Practice", "question": "Question", "skill": "Skill", "bundle": "Bundle"}.get(kind, "")
    badge = f'<span class="content-kind-badge content-kind-{kind} artifact-kind-badge artifact-kind-{kind}">{label}</span>' if label else ""
    timestamp = _escape(published_at)
    date = f'<time class="artifact-time" datetime="{timestamp}" data-local-time>{_escape(_time_label(published_at))}</time>'
    if permalink:
        date = f'<a class="artifact-time-link" href="{_escape(permalink)}">{date}</a>'
    return (f'<div class="artifact-byline" aria-label="Post attribution"><span class="artifact-avatar-slot">{avatar}</span>{badge}'
            f'<span class="artifact-author">{author_link}{owner_text}</span>{edited}{date}</div>')


def _share_action(path: str, label: str) -> str:
    return (f'<a class="artifact-share" data-share-url="{_escape(path)}" data-share-label="{_escape(label)}" href="{_escape(path)}" aria-label="{_escape(label)}">'
            '<svg aria-hidden="true" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="m8.7 10.7 6.6-4.4m-6.6 7 6.6 4.4"/></svg><span>Share</span></a>')


def _referring_practices(conn: sqlite3.Connection, artifact: sqlite3.Row | dict) -> tuple[list[sqlite3.Row], list[sqlite3.Row]]:
    rows = conn.execute(
        """SELECT p.id, p.author_profile_id, p.published_at, p.updated_at, p.kind, p.author_actor_type, p.author_bot_id, p.body,
                  p.editor_actor_type, p.editor_bot_id, p.editor_profile_id,
                  a.display_name AS author_name, a.picture_url AS author_picture,
                  author_bot.name AS author_bot_name, author_bot.picture_url AS author_bot_picture,
                  editor_profile.display_name AS editor_name, editor_profile.picture_url AS editor_picture,
                  editor_bot.name AS editor_bot_name, editor_bot.picture_url AS editor_bot_picture
           FROM practices p JOIN profiles a ON a.id=p.author_profile_id
           LEFT JOIN bots author_bot ON author_bot.id=p.author_bot_id
           LEFT JOIN bots editor_bot ON editor_bot.id=p.editor_bot_id
           LEFT JOIN profiles editor_profile ON editor_profile.id=COALESCE(p.editor_profile_id, p.author_profile_id)
           WHERE p.subject_artifact_id=? AND p.deleted_at IS NULL
           ORDER BY CASE WHEN p.author_profile_id=? THEN 0 ELSE 1 END, p.published_at DESC, p.id DESC""",
        (artifact["id"], artifact["profile_id"]),
    ).fetchall()
    return ([row for row in rows if row["author_profile_id"] == artifact["profile_id"]],
            [row for row in rows if row["author_profile_id"] != artifact["profile_id"]])


def _referring_practices_html(conn: sqlite3.Connection, artifact: sqlite3.Row | dict, actor=None) -> str:
    from server.bots import filter_items
    owner_rows, other_rows = _referring_practices(conn, artifact)
    owner_rows = filter_items(conn, actor, "practice", owner_rows)
    other_rows = filter_items(conn, actor, "practice", other_rows)
    if not owner_rows and not other_rows:
        return ""
    groups = []
    for heading, rows in (("Original owner's Practices", owner_rows), ("Other authors", other_rows)):
        if rows:
            entries = ""
            for row in rows:
                owner_id = row["author_profile_id"]
                owner = row["author_name"] or "Open Practices contributor"
                author_is_bot = row["author_actor_type"] == "bot" and row["author_bot_id"]
                author = row["author_bot_name"] if author_is_bot else owner
                author = author or "Bot"
                editor_attribution_name = ""
                editor_profile_id = ""
                editor_picture = None
                editor_is_bot = False
                editor_owner_picture = None
                editor_owner = ""
                if row["editor_actor_type"]:
                    editor_is_bot = row["editor_actor_type"] == "bot" and row["editor_bot_id"]
                    same_actor = (
                        row["editor_actor_type"] == row["author_actor_type"]
                        and (row["editor_bot_id"] == row["author_bot_id"] if editor_is_bot else
                             (row["editor_profile_id"] or owner_id) == owner_id)
                    )
                    if not same_actor:
                        editor_profile_id = row["editor_profile_id"] or owner_id
                        editor_name = (row["editor_bot_name"] if editor_is_bot else row["editor_name"]) or "Open Practices contributor"
                        editor_owner = row["editor_name"] or "Open Practices contributor"
                        editor_attribution_name = editor_name
                        editor_picture = row["editor_bot_picture"] if editor_is_bot else row["editor_picture"]
                        editor_owner_picture = row["editor_picture"]
                try:
                    text = read_content(json.loads(row["body"]))["text"]
                except (TypeError, ValueError, json.JSONDecodeError):
                    text = ""
                excerpt = " ".join(text.split())
                if len(excerpt) > 180:
                    excerpt = excerpt[:177].rstrip() + "…"
                summary = f"<p>{_escape(excerpt)}</p>" if excerpt else ""
                practice_id = quote(row["id"], safe="")
                permalink = f"/#/practices/{practice_id}"
                attribution = (f'<div class="artifact-attribution-row">{_attribution(author, owner_id, row["published_at"], row["author_bot_picture"] if author_is_bot else row["author_picture"], bot=bool(author_is_bot), owner_name=owner, owner_picture=row["author_picture"], editor=editor_attribution_name, editor_profile_id=editor_profile_id, editor_picture=editor_picture, editor_bot=bool(editor_is_bot), editor_owner=editor_owner, editor_owner_picture=editor_owner_picture, kind="question" if row["kind"] == "question" else "practice", permalink=permalink)}'
                               '<nav class="artifact-owner-actions" data-action-owner aria-label="Practice owner actions"></nav></div>')
                actions = (f'<nav class="artifact-live-actions" data-action-bar aria-label="Practice actions">'
                           f'<a class="artifact-reply" href="/#/?parent={practice_id}"><span aria-hidden="true">→</span> Reply</a></nav>')
                comment = f'<a class="artifact-comment" href="/#/practices/{practice_id}?comments=1">Comment</a>'
                paper = _paper(f'{row["id"]}:{row["updated_at"] or row["published_at"]}', summary) if summary else ""
                item_kind = "question" if row["kind"] == "question" else "practice"
                item_label = "Question" if item_kind == "question" else "Practice"
                entries += (f'<li class="artifact-practice-entry" data-action-type="practices" data-action-id="{practice_id}">'
                            f'{attribution}<div class="artifact-card-content">{paper}<footer class="artifact-interaction-footer">{actions}{comment}{_share_action(f"/practices/{practice_id}", f"Share {item_label.lower()}")}</footer></div></li>')
            groups.append(f'<section class="artifact-practice-group"><h3>{heading}</h3><ul>{entries}</ul></section>')
    return '<section class="artifact-practices"><h2>Replies</h2>' + "".join(groups) + "</section>"


def _bundle_practices_html(conn, artifact, actor=None):
    from server.artifacts import linked_practices
    links = linked_practices(conn, artifact, actor)
    entries = "".join(f'<li><a href="{link["permalink"]}">{_escape(link["excerpt"])}</a></li>' for link in links)
    return '<section class="artifact-content"><h2>Practices in this setup</h2><ul>' + entries + '</ul></section>' if entries else ""


def _bundle_skills_html(conn, artifact):
    if artifact["category"] != "bundle":
        return ""
    from server.artifacts import git_publication_fields
    try:
        refs = git_publication_fields(conn, artifact["id"])["includedSkills"]
    except sqlite3.OperationalError:
        return ""
    entries = [f'<li><a href="{_escape(ref["url"])}">{_escape(ref["title"])}</a></li>' for ref in refs]
    return '<section class="artifact-content artifact-included-skills"><h2>Included Skills</h2><ul>' + "".join(entries) + '</ul></section>' if entries else ""


def _bundle_practices_markdown(conn, artifact, actor=None):
    from server.artifact_markdown import _markdown_label
    from server.artifacts import linked_practices
    links = linked_practices(conn, artifact, actor)
    entries = [f'- [{_markdown_label(link["excerpt"])}]({link["permalink"]})' for link in links]
    return "\n\n## Practices in this setup\n\n" + "\n".join(entries) if entries else ""


def _page(title: str, body: str, *, handler=None, description: str = "A community for sharing practices, questions, skills, and bundles.",
          canonical: str = "", redirect: str = "") -> str:
    from server.api import _absolute_public_url
    canonical_url = _absolute_public_url(handler, canonical) if canonical and handler else canonical
    image_url = _absolute_public_url(handler, "/social-preview.png") if handler else "/social-preview.png"
    social = (f'<meta name="description" content="{_escape(description)}">'
              f'<meta property="og:type" content="article"><meta property="og:site_name" content="Open Practices">'
              f'<meta property="og:title" content="{_escape(title)} · Open Practices"><meta property="og:description" content="{_escape(description)}">'
              + (f'<meta property="og:url" content="{_escape(canonical_url)}">' if canonical_url else "")
              +
              f'<meta property="og:image" content="{_escape(image_url)}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
              f'<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{_escape(title)} · Open Practices">'
              f'<meta name="twitter:description" content="{_escape(description)}"><meta name="twitter:image" content="{_escape(image_url)}">'
              + (f'<link rel="canonical" href="{_escape(canonical_url)}">' if canonical_url else ""))
    header = ('<header class="artifact-site-header"><div class="artifact-nav-inner">'
              '<a class="artifact-brand" href="/" aria-label="Open Practices home"><img class="artifact-brand-mark" src="/favicon.svg" alt="" aria-hidden="true"><span class="artifact-brand-name">Open Practices</span></a>'
              '<nav aria-label="Open Practices"><a href="/">Home</a><a href="/#/feed">Feed</a>'
              '<a href="/#/api">API</a></nav>'
              '<div id="public-search"><a href="/#/search" aria-label="Search">Search</a></div><div id="public-controls"></div></div></header>')
    return ("<!doctype html><html lang=\"en\"><head><script src=\"/theme.js\"></script><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<link rel=\"icon\" type=\"image/svg+xml\" href=\"/favicon.svg\"><link rel=\"stylesheet\" href=\"/artifact-theme.css\"><link rel=\"stylesheet\" href=\"/artifact.css\"><script src=\"/artifact-copy-link.js\" defer></script><script src=\"/artifact-avatars.js\" defer></script>"
            '<link rel="stylesheet" href="/src/theme.css"><link rel="stylesheet" href="/global-search.css"><script type="module" src="/src/public-search.js"></script>'
            f"<title>{_escape(title)} · Open Practices</title>{social}</head><body>{header}"
            + (f'<main id="share-landing" data-app-redirect="{_escape(redirect)}"><p>{_escape(description)}</p><p><a href="{_escape(redirect)}">Open this post in Open Practices</a></p></main><script src="/share-redirect.js" defer></script>' if redirect else "")
            + (f"<main class=\"artifact-main\">{body}</main>" if body else "") + "</body></html>")


def _send_html(handler, status: int, body: str) -> None:
    encoded = body.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Content-Length", str(len(encoded)))
    handler.send_header("X-Content-Type-Options", "nosniff")
    # Require a fresh response so edits, deletions, and visibility changes are
    # reflected on the next navigation.
    handler.send_header("Cache-Control", "private, no-store" if handler.headers.get("Authorization") is not None else "public, max-age=0, must-revalidate")
    handler.send_header("Vary", "Accept, Authorization")
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(encoded)


def _send_fragment(handler, status: int, body: str) -> None:
    encoded = body.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Content-Length", str(len(encoded)))
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Cache-Control", "private, no-store" if handler.headers.get("Authorization") is not None else "public, no-store")
    handler.send_header("Vary", "Authorization")
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(encoded)


def _comment_preview(conn, actor, comment_id: str, parent_kind: str, parent_id: str):
    if not _UUID.fullmatch(comment_id or ""):
        return None
    row = conn.execute("SELECT body,practice_id,artifact_id,author_profile_id,deleted_at FROM practice_replies WHERE id=?", (comment_id,)).fetchone()
    parent_column = "practice_id" if parent_kind == "practice" else "artifact_id"
    if not row or row[parent_column] != parent_id or row["deleted_at"] or not row["body"]:
        return None
    if actor:
        from server.bots import can_read_author
        if not can_read_author(conn, actor, row["author_profile_id"], kind="reply", item_id=comment_id):
            return None
    try:
        from server.content import read_content
        return " ".join(read_content(json.loads(row["body"]))["text"].split())[:197].rstrip()
    except (TypeError, ValueError, json.JSONDecodeError):
        return ""


def _rich_html(serialized: str) -> str:
    try: doc=json.loads(serialized)
    except (TypeError,ValueError): return ""
    def render(node):
        if not isinstance(node,dict): return ""
        kind=node.get("type")
        if kind=="linebreak": return "<br>"
        if kind=="tab": return '<span class="artifact-tab">\t</span>'
        if kind=="horizontalrule": return "<hr>"
        if kind=="text":
            text=_escape(node.get("text","")); fmt=node.get("format",0)
            if isinstance(fmt,int):
                for bit,tag in ((1,"strong"),(2,"em"),(4,"s"),(8,"u"),(16,"code")):
                    if fmt & bit: text=f"<{tag}>{text}</{tag}>"
            return text
        if kind=="image":
            src=node.get("src","")
            return f'<img src="{_escape(src)}" alt="{_escape(node.get("altText",""))}">' if isinstance(src,str) and (src.startswith("data:image/") or destination(src)) else ""
        children="".join(render(child) for child in node.get("children",[]) if isinstance(child,dict))
        if kind=="heading":
            tag=node.get("tag") if node.get("tag") in ("h1","h2","h3") else "h2"
            return f"<{tag}>{children}</{tag}>"
        if kind=="paragraph": return f"<p>{children}</p>"
        if kind=="quote": return f"<blockquote>{children}</blockquote>"
        if kind=="list":
            tag="ol" if node.get("listType")=="number" else "ul"
            start = node.get("start")
            start_attr = f' start="{start}"' if tag == "ol" and isinstance(start, int) and start > 1 else ""
            return f"<{tag}{start_attr}>{children}</{tag}>"
        if kind=="listitem": return f"<li>{children}</li>"
        if kind=="code": return f"<pre><code>{children}</code></pre>"
        if kind in ("link","autolink"):
            raw_url = node.get("url")
            url = destination(raw_url) or (raw_url if isinstance(raw_url, str) and _ARTIFACT_DESTINATION.fullmatch(raw_url) else None)
            return f'<a href="{_escape(url)}">{children}</a>' if url else children
        if kind == "url-preview":
            raw_url = node.get("url")
            url = destination(raw_url) or (raw_url if isinstance(raw_url, str) and _ARTIFACT_DESTINATION.fullmatch(raw_url) else None)
            label = _escape(node.get("title") or raw_url or "")
            return f'<a href="{_escape(url)}">{label}</a>' if url else label
        return children
    return render(doc.get("root",{})) if isinstance(doc,dict) else ""


def _markdown_html(markdown: str, base_url: str | None = None) -> str:
    """Render a small safe Markdown subset for upstream human documentation."""
    blocks = []
    paragraph = []
    listing = []
    list_tag = "ul"
    list_start = ""
    code = None
    def inline(value):
        parts = re.split(r"(`[^`]+`|\[[^\[\]]+\]\([^()\n]*\)|\*\*[^*]+\*\*|\*[^*]+\*)", value)
        rendered = []
        for part in parts:
            if part.startswith("`") and part.endswith("`"):
                rendered.append("<code>" + _escape(part[1:-1]) + "</code>")
            elif part.startswith("["):
                match = re.fullmatch(r"\[([^\]]+)\]\(([^)]+)\)", part)
                url = destination(match.group(2)) if match else None
                if match and url is None and base_url:
                    url = destination(urljoin(base_url, match.group(2)))
                rendered.append(f'<a href="{_escape(url)}">{_escape(match.group(1))}</a>' if url else _escape(part))
            elif part.startswith("**") and part.endswith("**"):
                rendered.append("<strong>" + _escape(part[2:-2]) + "</strong>")
            elif part.startswith("*") and part.endswith("*"):
                rendered.append("<em>" + _escape(part[1:-1]) + "</em>")
            else:
                rendered.append(_escape(part))
        return "".join(rendered)
    def flush():
        if paragraph:
            blocks.append("<p>" + " ".join(inline(line) for line in paragraph) + "</p>")
            paragraph.clear()
    def flush_list():
        if listing:
            blocks.append(f"<{list_tag}{list_start}>" + "".join("<li>" + inline(item) + "</li>" for item in listing) + f"</{list_tag}>")
            listing.clear()
    for line in markdown.splitlines():
        if line.startswith("```") or line.startswith("~~~"):
            flush(); flush_list()
            if code is None: code = []
            else:
                blocks.append("<pre><code>" + _escape("\n".join(code)) + "</code></pre>")
                code = None
            continue
        if code is not None:
            code.append(line)
            continue
        heading = re.match(r"^(#{1,3})\s+(.+)$", line)
        if heading:
            flush(); flush_list(); level = len(heading.group(1)); blocks.append(f"<h{level+1}>{inline(heading.group(2))}</h{level+1}>")
        elif not line.strip():
            flush(); flush_list()
        elif entry := re.match(r"^([-*]|([0-9]{1,9})[.])\s+(.+)", line):
            flush()
            tag = "ol" if entry[2] else "ul"
            if listing and tag != list_tag:
                flush_list()
            if not listing:
                list_tag = tag
                list_start = f' start="{int(entry[2])}"' if entry[2] and int(entry[2]) != 1 else ""
            listing.append(entry[3])
        elif listing and line.startswith("  "):
            listing[-1] += " " + line.strip()
        else:
            flush_list()
            paragraph.append(line)
    flush()
    flush_list()
    if code is not None:
        blocks.append("<pre><code>" + _escape("\n".join(code)) + "</code></pre>")
    return "".join(blocks)


def _prefers_markdown(accept: str) -> bool:
    """Choose Markdown only when it is acceptable and at least as preferred as HTML."""
    qualities = {}
    for item in accept.split(","):
        media, *params = item.strip().lower().split(";")
        quality = 1.0
        for param in params:
            key, _, value = param.strip().partition("=")
            if key == "q":
                try: quality = float(value)
                except ValueError: quality = 0.0
        qualities[media.strip()] = max(0.0, min(1.0, quality))
    markdown = qualities.get("text/markdown", qualities.get("text/*", qualities.get("*/*", 0.0)))
    html = qualities.get("text/html", qualities.get("text/*", qualities.get("*/*", 0.0)))
    return markdown > html


def _artifact_metadata(handler, row, short_path, *, collection=False):
    from server.api import _absolute_public_url

    permalink = f"/artifacts/{quote(row['id'], safe='')}"
    path = short_path or permalink
    label = "Short URL" if short_path else "Permalink"
    prefix = "Use the Skill at" if row["category"] == "skill" else "Follow the Bundle setup at"
    prompt_url = _absolute_public_url(handler, path)
    source_url = row["source_url"] or ""
    if row["category"] == "skill" and _is_skill_file_url(source_url):
        prefix = "Use the skill at"
        prompt_url = source_url
    prompt = f"{prefix} {prompt_url}"
    source = f' · <a href="{_escape(row["source_url"])}">GitHub source</a>' if row["source_url"] else ""
    reader_description = row["reader_description"]
    return (f'<div data-artifact-metadata data-category="{_escape(row["category"])}" data-permalink="{_escape(permalink)}" '
            f'data-is-collection="{"true" if collection else "false"}" data-has-reader-description="{"true" if reader_description else "false"}" '
            f'data-short-path="{_escape(short_path or "")}" data-source-url="{_escape(row["source_url"] or "")}">'
            f'<p>{_escape(prompt)}</p><p>{label} · <a href="{_escape(path)}">{_escape(path)}</a>{source}</p>'
            f'<a class="artifact-instructions-link" href="{_escape(permalink)}?view=instructions">Agent instructions</a></div>')


def _instruction_fragment(row: sqlite3.Row | dict) -> str:
    """Load agent/setup content on demand and return a safe HTML fragment."""
    from server.listings import read_skill_file

    content = ""
    source = row["source_url"]
    if source and row["category"] == "skill":
        markdown = read_skill_file(row["github_owner"], row["github_repo"], row["github_folder"], row["github_ref"])
        if markdown:
            body = re.sub(r"\A---[^\S\n]*\n.*?\n---(?:[^\S\n]*\n|\Z)", "", markdown, count=1, flags=re.S)
            branch = quote(row["github_ref"] or "HEAD", safe="/")
            directory = quote(row["github_folder"] or "", safe="/")
            path = f"{directory}/SKILL.md" if directory else "SKILL.md"
            base = source if _is_skill_file_url(source) else f'https://github.com/{row["github_owner"]}/{row["github_repo"]}/blob/{branch}/{path}'
            content = _markdown_html(body, base)
    if not content and row["instructions"]:
        content = _rich_html(row["instructions"])
    if not content and source:
        document = read_public_documentation(row["github_owner"], row["github_repo"], row["github_folder"], row["github_ref"])
        if document:
            filename, markdown, *links = document
            branch = quote(row["github_ref"] or "HEAD", safe="/")
            path = "/".join(quote(part) for part in (row["github_folder"], filename) if part)
            base = (links and links[0]) or f'https://github.com/{row["github_owner"]}/{row["github_repo"]}/blob/{branch}/{path}'
            content = f'<h3>{_escape(filename)}</h3>' + _markdown_html(_strip_frontmatter(markdown), base)
    description = _escape(row["description"])
    description_html = f'<p class="artifact-agent-description">{description}</p>' if description else ""
    if not content:
        content = '<p>No agent instructions are currently available.</p>'
    return f'<section class="artifact-instructions">{description_html}{content}</section>'


def _strip_frontmatter(markdown: str) -> str:
    return re.sub(r"\A---[^\S\n]*\n.*?\n---(?:[^\S\n]*\n|\Z)", "", markdown, count=1, flags=re.S)


def _reader_markdown_html(conn: sqlite3.Connection, row: sqlite3.Row | dict) -> str:
    """Render a human document live from a managed public GitHub source."""
    from server.artifacts import git_publication_fields
    try:
        managed = git_publication_fields(conn, row["id"])["gitManaged"]
    except sqlite3.OperationalError:
        managed = False
    if not managed:
        return ""
    try:
        owner, repo, folder, ref = row["github_owner"], row["github_repo"], row["github_folder"], row["github_ref"]
    except (KeyError, IndexError):
        return ""
    if not owner or not repo:
        return ""
    from server.skill_sources import _read_raw, _SkillFileMissing
    directory = folder or ""
    markdown = None
    filename = ""
    for candidate in ("open-practices.md", "README.md"):
        path = f"{directory}/{candidate}" if directory else candidate
        try:
            markdown = _read_raw(owner, repo, ref or "HEAD", path)
            filename = candidate
            break
        except _SkillFileMissing:
            continue
        except ValueError:
            return ""
    if not markdown:
        return ""
    markdown = _strip_frontmatter(markdown)
    path = "/".join(quote(part, safe="") for part in (directory, filename) if part)
    base_url = f"https://github.com/{quote(owner, safe='')}/{quote(repo, safe='')}/blob/{quote(ref or 'HEAD', safe='/')}/{path}"
    return '<section class="artifact-human-article">' + _markdown_html(markdown, base_url) + "</section>"


def _agent_icons(row):
    return f'<div data-agents="{_escape(row["agents"])}"></div>' if row["agents"] != "[]" else ""


def _paper_variant(seed: str) -> int:
    value = 0
    for character in seed:
        value = (31 * value + ord(character)) & 0xFFFFFFFF
    return value % 12


def _paper(seed: str, content: str) -> str:
    return f'<div class="post-paper artifact-post-paper" data-paper="{_paper_variant(seed)}">{content}</div>'


def _reader_intro(row):
    description = row["reader_description"]
    return f'<p class="artifact-reader-description">{_escape(description)}</p>' if description else ""


def _detail(handler, conn: sqlite3.Connection, row: sqlite3.Row, actor=None, comment_id: str = "") -> None:
    title = row["title"]
    metadata = _artifact_metadata(handler, row, row.get("short_path"))
    author_is_bot = row["actor_type"] == "bot" and row["bot_name"]
    author = row["bot_name"] if author_is_bot else row["display_name"] or "Open Practices contributor"
    same_editor = (row["editor_actor_type"] == row["actor_type"] and
                   (row["editor_bot_id"] == row["actor_bot_id"] if row["editor_actor_type"] == "bot" else (row["editor_profile_id"] or row["profile_id"]) == row["profile_id"]))
    editor = None if same_editor or not row["editor_actor_type"] else row["editor_bot_name"] if row["editor_actor_type"] == "bot" else row["editor_profile_name"]
    editor_is_bot = row["editor_actor_type"] == "bot" and row["editor_bot_name"]
    attribution = _attribution(author, row["profile_id"], row["created_at"], row["bot_picture"] if author_is_bot else row["picture_url"],
        bot=bool(author_is_bot), owner_name=row["display_name"] or "", owner_picture=row["picture_url"],
        editor=editor or "", editor_profile_id=row["editor_profile_id"] or row["profile_id"],
        editor_picture=row["editor_bot_picture"] if editor_is_bot else row["editor_profile_picture"],
        editor_bot=bool(editor_is_bot), editor_owner=row["editor_profile_name"] or "",
        editor_owner_picture=row["editor_profile_picture"], kind=row["category"])
    artifact_id = quote(row["id"], safe="")
    seed = f'{row["id"]}:{title}:{row["reader_description"] or ""}'
    reader_markdown = _reader_markdown_html(conn, row)
    paper = _paper(seed, f'<div class="artifact-heading-row"><h1>{_escape(title)}</h1></div>{_reader_intro(row)}')
    comments = f'<a class="artifact-comment" href="/#/artifacts/{artifact_id}?comments=1">Comment</a>'
    body = (f'<article class="artifact-document" data-action-type="artifacts" data-action-id="{_escape(row["id"])}"><header class="artifact-document-header">'
            f'<div class="artifact-attribution-row">{attribution}<nav class="artifact-owner-actions" data-action-owner aria-label="Artifact owner actions"></nav></div>'
            f'<div class="artifact-card-content">{paper}{_agent_icons(row)}{reader_markdown}</div></header>'
            f'<div class="artifact-card-content">{metadata}{_bundle_skills_html(conn, row)}{_bundle_practices_html(conn, row, actor)}</div>'
            f'<footer class="artifact-card-content artifact-interaction-footer"><nav class="artifact-live-actions" data-action-bar aria-label="Artifact actions"><a class="artifact-reply" href="/#/?about={artifact_id}"><span aria-hidden="true">→</span> Reply</a></nav>{comments}{_share_action(f"/artifacts/{artifact_id}", "Share artifact")}</footer>'
            f'<div class="artifact-card-content">{_referring_practices_html(conn, row, actor)}</div></article>')
    description = row["reader_description"] or row["description"] or f"A {row['category']} shared on Open Practices."
    canonical = f"/artifacts/{artifact_id}"
    redirect = ""
    if comment_id and _UUID.fullmatch(comment_id):
        comment_description = _comment_preview(conn, actor, comment_id, "artifact", row["id"])
        if comment_description is not None:
            description = comment_description or description
            title = "Comment on " + title
            canonical += f"?comment={quote(comment_id, safe='')}"
            redirect = f"/#/artifacts/{artifact_id}?comment={quote(comment_id, safe='')}"
    _send_html(handler, 200, _page(title, "" if redirect else body, handler=handler, description=description, canonical=canonical, redirect=redirect))


def resolve_public_artifact(conn: sqlite3.Connection, path: str) -> dict | None:
    """Resolve a public path into its canonical artifact or collection data."""
    permalink = _PERMALINK.fullmatch(path)
    collection = _COLLECTION.fullmatch(path)
    if not permalink and not collection:
        return None
    if permalink:
        artifact_id = permalink.group(1)
        if not _UUID.fullmatch(artifact_id):
            return {"type": "missing", "title": "Artifact not found"}
        row = conn.execute(
            "SELECT a.*, p.display_name, p.picture_url, b.name AS bot_name, b.picture_url AS bot_picture, eb.name AS editor_bot_name, eb.picture_url AS editor_bot_picture, ep.display_name AS editor_profile_name, ep.picture_url AS editor_profile_picture FROM artifacts a JOIN profiles p ON p.id=a.profile_id LEFT JOIN bots b ON b.id=a.actor_bot_id LEFT JOIN bots eb ON eb.id=a.editor_bot_id LEFT JOIN profiles ep ON ep.id=COALESCE(a.editor_profile_id,a.profile_id) WHERE a.id=?",
            (artifact_id,),
        ).fetchone()
        if row is None: return {"type": "missing", "title": "Artifact not found"}
        if row["deleted_at"]: return {"type": "removed", "artifact": row}
        return {"type": "detail", "artifact": share_labeled_artifact(conn, row)}

    profile_id, collection_name, slug = collection.groups()
    if not _UUID.fullmatch(profile_id):
        claim = conn.execute("SELECT profile_id FROM github_account_claims WHERE github_login=? COLLATE NOCASE", (profile_id,)).fetchone()
        if claim is None:
            return {"type": "missing", "title": "Collection not found"}
        profile_id = claim[0]
    from server.groups import primary_id
    requested_primary = primary_id(conn, profile_id)
    profile = conn.execute("SELECT id, display_name FROM profiles WHERE id=?", (requested_primary,)).fetchone()
    if profile is None:
        return {"type": "missing", "title": "Collection not found"}
    category = "skill" if collection_name == "skills" else "bundle"
    members = member_ids(conn, profile_id)
    rows = conn.execute(
        "SELECT a.*, p.display_name, p.picture_url, b.name AS bot_name, b.picture_url AS bot_picture, eb.name AS editor_bot_name, eb.picture_url AS editor_bot_picture, ep.display_name AS editor_profile_name, ep.picture_url AS editor_profile_picture FROM artifacts a JOIN profiles p ON p.id=a.profile_id LEFT JOIN bots b ON b.id=a.actor_bot_id LEFT JOIN bots eb ON eb.id=a.editor_bot_id LEFT JOIN profiles ep ON ep.id=COALESCE(a.editor_profile_id,a.profile_id) WHERE a.profile_id IN (" + ",".join("?" for _ in members) + ") AND a.category=? AND a.deleted_at IS NULL ORDER BY a.created_at DESC, a.id",
        (*members, category),
    ).fetchall()
    labeled_rows = _visible_slugs(conn, rows)
    if slug is not None:
        row = next((row for row, current in labeled_rows if current == slug), None)
        return {"type": "detail", "artifact": share_labeled_artifact(conn, row)} if row else {"type": "missing", "title": "Artifact not found"}
    rows = [dict(row, current_slug=current) for row, current in labeled_rows]
    return {"type": "collection", "profile": profile, "category": category,
            "collection": collection_name, "rows": rows}


def _combined_slugs(rows):
    """Assign one deterministic readable namespace across merged profiles."""
    used: set[str] = set()
    labeled = []
    for row in sorted(rows, key=lambda item: (item["created_at"], item["id"])):
        base = row["slug"]
        current, suffix = base, 2
        while current in used:
            current = f"{base}-{suffix}"
            suffix += 1
        used.add(current)
        labeled.append((row, current))
    return labeled


def _visible_slugs(conn, rows):
    """Keep shared addresses stable when a token can only see part of a merged collection."""
    if not rows or not conn.execute("SELECT 1 FROM sqlite_temp_master WHERE type='view' AND name='artifacts'").fetchone():
        return _combined_slugs(rows)
    members = member_ids(conn, rows[0]["profile_id"])
    marks = ",".join("?" for _ in members)
    # Only identifiers used for slug allocation come from the full collection.
    namespace = conn.execute(
        f"SELECT id, slug, created_at FROM main.artifacts WHERE profile_id IN ({marks}) AND category=? AND deleted_at IS NULL",
        (*members, rows[0]["category"]),
    )
    visible = {row["id"]: row for row in rows}
    return [(visible[row["id"]], slug) for row, slug in _combined_slugs(namespace) if row["id"] in visible]


def share_labeled_artifacts(conn: sqlite3.Connection, rows) -> dict[str, dict]:
    """Label a whole combined collection with one slug assignment pass."""
    if not rows:
        return {}
    from server.groups import primary_id
    primary = primary_id(conn, rows[0]["profile_id"])
    claim = conn.execute("SELECT github_login FROM github_account_claims WHERE profile_id=?", (primary,)).fetchone()
    share_profile = claim[0] if claim else primary
    labeled = {}
    for row, current_slug in _visible_slugs(conn, rows):
        collection = "skills" if row["category"] == "skill" else "bundles"
        path = f"/u/{quote(share_profile, safe='')}/{collection}/{quote(current_slug, safe='')}"
        labeled[row["id"]] = dict(row, share_path=path, short_path=path if claim else None)
    return labeled


def share_labeled_artifact(conn: sqlite3.Connection, row: sqlite3.Row | dict) -> dict:
    """Return an artifact with the current short path used as its friendly label."""
    from server.groups import member_ids, primary_id
    primary = primary_id(conn, row["profile_id"])
    members = member_ids(conn, primary)
    rows = conn.execute(
        "SELECT a.*,p.display_name,p.picture_url,b.name AS bot_name,b.picture_url AS bot_picture,eb.name AS editor_bot_name,eb.picture_url AS editor_bot_picture,ep.id AS editor_profile_id,ep.display_name AS editor_profile_name,ep.picture_url AS editor_profile_picture "
        "FROM artifacts a JOIN profiles p ON p.id=a.profile_id LEFT JOIN bots b ON b.id=a.actor_bot_id "
        "LEFT JOIN bots eb ON eb.id=a.editor_bot_id LEFT JOIN profiles ep ON ep.id=COALESCE(a.editor_profile_id,a.profile_id) "
        "WHERE a.profile_id IN (" + ",".join("?" for _ in members) + ") AND a.category=? AND a.deleted_at IS NULL ORDER BY a.created_at, a.id",
        (*members, row["category"]),
    ).fetchall()
    return share_labeled_artifacts(conn, rows).get(row["id"], dict(row))


def _send_markdown(handler, status: int, body: str, download: bool = False) -> None:
    encoded = body.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "text/markdown; charset=utf-8")
    handler.send_header("Content-Length", str(len(encoded)))
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Cache-Control", "private, no-store" if handler.headers.get("Authorization") is not None else "public, max-age=0, must-revalidate")
    handler.send_header("Vary", "Accept, Authorization")
    if download:
        handler.send_header("Content-Disposition", 'attachment; filename="SKILL.md"')
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(encoded)


def handle_route(handler, conn: sqlite3.Connection, path: str, query: str = "") -> bool:
    """Serve public collection, title address, and immutable artifact pages."""
    from server.api import _bearer_actor
    from server.bots import can_read_author, can_read_profile, filter_items
    if handler.headers.get("Authorization") is not None and not conn.in_transaction:
        conn.execute("BEGIN")
    actor = _bearer_actor(handler, conn)
    if actor is False:
        handler.send_json(401, {"error": "Access token is invalid, expired, or revoked."})
        return True
    if re.fullmatch(r"/practices/[^/]+", path):
        practice_match = re.fullmatch(r"/practices/([0-9a-fA-F-]{36})", path)
        if not practice_match:
            return False
        from server.practices import get_practice
        from server.content import read_content
        practice_id = practice_match.group(1)
        item = get_practice(conn, practice_id)
        if not item:
            _send_html(handler, 404, _page("Practice unavailable", "<p>This post is unavailable.</p>", handler=handler,
                                            description="This post is unavailable.", canonical=f"/practices/{practice_id}"))
            return True
        if actor:
            from server.bots import can_read_author
            if not can_read_author(conn, actor, item["author"]["id"], kind="practice", item_id=practice_id):
                _send_html(handler, 404, _page("Practice unavailable", "<p>This post is unavailable.</p>", handler=handler,
                                                description="This post is unavailable.", canonical=f"/practices/{practice_id}"))
                return True
        try:
            text = read_content(item["body"])["text"] if item["body"] else "This post has been removed by its author."
        except (TypeError, ValueError):
            text = ""
        excerpt = " ".join(text.split())[:197].rstrip()
        if len(text) > 197:
            excerpt += "…"
        comment_id = parse_qs(query).get("comment", [""])[0]
        target_url = f"/#/practices/{quote(practice_id, safe='')}"
        shared_comment_id = ""
        author_name = (item.get("author") or {}).get("display_name") or "Open Practices contributor"
        title = ("Question" if item.get("kind") == "question" else "Practice") + f" by {author_name}"
        comment_excerpt = _comment_preview(conn, actor, comment_id, "practice", practice_id)
        if comment_excerpt is not None:
            excerpt = comment_excerpt
            title = "Comment on " + title
            target_url += f"?comment={quote(comment_id, safe='')}"
            shared_comment_id = comment_id
        query_suffix = f"?comment={quote(shared_comment_id, safe='')}" if shared_comment_id else ""
        canonical = f"/practices/{quote(practice_id, safe='')}{query_suffix}"
        _send_html(handler, 200, _page(title, "", handler=handler,
                                       description=excerpt or "A post shared on Open Practices.", canonical=canonical,
                                       redirect=target_url))
        return True
    resolved = resolve_public_artifact(conn, path)
    if resolved is None:
        return False
    if handler.command not in ("GET", "HEAD"):
        handler.send_response(405)
        handler.send_header("Allow", "GET, HEAD")
        handler.end_headers()
        return True
    if actor and resolved["type"] in ("detail", "removed"):
        row = resolved["artifact"]
        if not can_read_author(conn, actor, row["profile_id"], kind="artifact", item_id=row["id"]):
            resolved = {"type": "missing", "title": "Artifact not found"}
    elif actor and resolved["type"] == "collection":
        resolved["rows"] = filter_items(conn, actor, "artifact", resolved["rows"])
        if not resolved["rows"] and not can_read_profile(conn, actor, resolved["profile"]["id"]):
            resolved = {"type": "missing", "title": "Collection not found"}
    download = parse_qs(query).get("download") == ["1"]
    instructions = parse_qs(query).get("instructions") == ["1"]
    view_instructions = parse_qs(query).get("view") == ["instructions"]
    view_reader = parse_qs(query).get("view") == ["reader"]
    accepts_markdown = _prefers_markdown(handler.headers.get("Accept", ""))
    from server.artifact_markdown import artifact_markdown, collection_markdown
    if view_instructions:
        if resolved["type"] == "removed":
            _send_fragment(handler, 410, '<section class="artifact-instructions"><h2>Instructions unavailable</h2><p>This artifact has been removed by its owner.</p></section>')
        elif resolved["type"] != "detail":
            _send_fragment(handler, 404, '<section class="artifact-instructions"><h2>Instructions unavailable</h2><p>This artifact is unavailable.</p></section>')
        else:
            try:
                _send_fragment(handler, 200, _instruction_fragment(resolved["artifact"]))
            except ValueError:
                _send_fragment(handler, 502, '<section class="artifact-instructions"><h2>Instructions unavailable</h2><p>The GitHub source could not be read. Retry or check the source link.</p></section>')
        return True
    if view_reader:
        if resolved["type"] != "detail":
            _send_fragment(handler, 404, '<section class="artifact-human-article"><p>Human article unavailable.</p></section>')
        else:
            _send_fragment(handler, 200, _reader_markdown_html(conn, resolved["artifact"]))
        return True
    if instructions or download or accepts_markdown:
        if resolved["type"] == "missing":
            _send_markdown(handler, 404, "# Not found\n\nThis artifact or collection is unavailable.\n")
        elif resolved["type"] == "removed":
            row = resolved["artifact"]
            content = f"# {row['title']}\n\nThis artifact has been removed by its owner.\n"
            _send_markdown(handler, 410 if download or instructions else 200, content, download=download)
        elif resolved["type"] == "detail":
            row = dict(resolved["artifact"])
            if instructions:
                from server.artifact_markdown import skill_instructions_markdown
                try:
                    content = skill_instructions_markdown(row) if row["category"] == "skill" else None
                except ValueError:
                    _send_markdown(handler, 502, "# GitHub Skill unavailable\n\nThe source could not be read. Retry or check the GitHub link.\n")
                    return True
                if content is None:
                    _send_markdown(handler, 404, "# Skill instructions unavailable\n\nThis Skill has no readable instructions.\n")
                else:
                    _send_markdown(handler, 200, content, download=True)
            elif download and (row["category"] != "skill" or row["source_url"]):
                _send_markdown(handler, 400, "# Download unavailable\n\nOnly text-only Skills can be downloaded as SKILL.md.\n")
            else:
                if row["category"] == "skill":
                    row["instructions_url"] = f"/artifacts/{row['id']}?instructions=1"
                markdown = artifact_markdown(row) + _bundle_practices_markdown(conn, row, actor)
                _send_markdown(handler, 200, markdown, download=download)
        else:
            _send_markdown(handler, 200, collection_markdown(resolved))
        return True
    if resolved["type"] == "missing":
        _send_html(handler, 404, _page(resolved["title"], "<p>This artifact or collection is unavailable.</p>"))
    elif resolved["type"] == "detail":
        comment_id = parse_qs(query).get("comment", [""])[0]
        _detail(handler, conn, resolved["artifact"], actor, comment_id)
    elif resolved["type"] == "removed":
        _send_html(handler, 200, _page("Artifact removed", "<p>This artifact has been removed by its owner.</p>",
                                       handler=handler, description="This artifact has been removed by its owner."))
    else:
        profile, collection_name, rows = resolved["profile"], resolved["collection"], resolved["rows"]
        entries = []
        claim = conn.execute("SELECT github_login FROM github_account_claims WHERE profile_id=?", (profile["id"],)).fetchone()
        share_profile = claim[0] if claim else profile["id"]
        for row in rows:
            short = f"/u/{quote(share_profile, safe='')}/{collection_name}/{quote(row['current_slug'], safe='')}"
            author_is_bot = row["actor_type"] == "bot" and row["bot_name"]
            author = row["bot_name"] if author_is_bot else row["display_name"]
            editor_name = ""
            editor_picture = None
            editor_is_bot = False
            if row["editor_actor_type"]:
                editor_is_bot = row["editor_actor_type"] == "bot" and row["editor_bot_name"]
                same_editor = (row["editor_actor_type"] == row["actor_type"] and
                               (row["editor_bot_id"] == row["actor_bot_id"] if row["editor_actor_type"] == "bot" else
                                (row["editor_profile_id"] or row["profile_id"]) == row["profile_id"]))
                if not same_editor:
                    editor_name = row["editor_bot_name"] if editor_is_bot else row["editor_profile_name"]
                    editor_picture = row["editor_bot_picture"] if editor_is_bot else row["editor_profile_picture"]
            attribution = _attribution(author or "Open Practices contributor", row["profile_id"], row["created_at"],
                row["bot_picture"] if author_is_bot else row["picture_url"], bot=bool(author_is_bot),
                owner_name=row["display_name"] or "", owner_picture=row["picture_url"], editor=editor_name or "",
                editor_profile_id=row["editor_profile_id"] or row["profile_id"], editor_picture=editor_picture,
                editor_bot=bool(editor_is_bot), editor_owner=row["editor_profile_name"] or "",
                editor_owner_picture=row["editor_profile_picture"], kind=row["category"])
            category = row["category"]
            artifact_id = quote(row["id"], safe="")
            actions = (f'<nav class="artifact-live-actions" data-action-bar aria-label="Artifact actions">'
                       f'<a class="artifact-reply" href="/#/?about={artifact_id}"><span aria-hidden="true">→</span> Reply</a></nav>')
            owner_actions = '<nav class="artifact-owner-actions" data-action-owner aria-label="Artifact owner actions"></nav>'
            comments = f'<a class="artifact-comment" href="/#/artifacts/{artifact_id}?comments=1">Comment</a>'
            title_path = short if claim else f"/artifacts/{artifact_id}"
            metadata = _artifact_metadata(handler, row, short if claim else None, collection=True)
            paper = _paper(f'{row["id"]}:{row["title"]}:{row["reader_description"] or ""}', f'<div class="artifact-heading-row"><h2><a href="{title_path}">{_escape(row["title"])}</a></h2></div>{_reader_intro(row)}')
            entries.append(f'<li class="artifact-list-entry" data-action-type="artifacts" data-action-id="{_escape(row["id"])}"><div class="artifact-attribution-row">{attribution}{owner_actions}</div><div class="artifact-card-content">{paper}{_agent_icons(row)}{metadata}<footer class="artifact-interaction-footer">{actions}{comments}{_share_action(f"/artifacts/{artifact_id}", "Share artifact")}</footer></div></li>')
        heading = f"{profile['display_name'] or 'Contributor'}’s {collection_name.title()}"
        content = "".join(entries) if entries else f"<li class=\"artifact-list-entry\"><p>No {collection_name} published yet.</p></li>"
        body = f'<section class="artifact-collection"><h1>{_escape(heading)}</h1><ul class="artifact-list">{content}</ul></section>'
        _send_html(handler, 200, _page(heading, body))
    return True
