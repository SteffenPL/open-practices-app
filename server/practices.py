"""Practice persistence and JSON serialization."""
from __future__ import annotations

import json
import sqlite3
import uuid
import base64
import binascii
from datetime import datetime, timezone
from urllib.parse import urlparse


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _safe_url(value: object, image: bool = False) -> bool:
    if not isinstance(value, str) or len(value) > 4096:
        return False
    if image and value.startswith("data:image/"):
        if len(value) > 420_000:
            return False
        mime, separator, encoded = value.partition(",")
        if not separator or mime not in ("data:image/png;base64", "data:image/jpeg;base64", "data:image/gif;base64", "data:image/webp;base64"):
            return False
        try:
            data = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError):
            return False
        if len(data) > 300_000:
            return False
        return ((mime.endswith("png;base64") and data.startswith(b"\x89PNG\r\n\x1a\n"))
                or (mime.endswith("jpeg;base64") and data.startswith(b"\xff\xd8\xff"))
                or (mime.endswith("gif;base64") and data.startswith((b"GIF87a", b"GIF89a")))
                or (mime.endswith("webp;base64") and len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"))
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc) and not parsed.username and not parsed.password


def _sanitize_node(node: object, depth: int = 0) -> tuple[dict, str, bool]:
    """Accept only the small Lexical schema rendered by the app."""
    if depth > 24 or not isinstance(node, dict):
        raise ValueError("Practice content has an invalid Lexical node.")
    kind = node.get("type") or ("root" if depth == 0 else None)
    version = node.get("version", 1)
    if not isinstance(version, int) or version != 1:
        raise ValueError("Practice content has an unsupported node version.")
    out: dict = {"type": kind, "version": 1}
    text = ""
    has_image = False
    if kind == "root":
        children = node.get("children")
        if not isinstance(children, list) or len(children) > 2000:
            raise ValueError("Practice content has invalid children.")
        clean = [_sanitize_node(child, depth + 1) for child in children]
        out.update({"direction": node.get("direction") if node.get("direction") in ("ltr", "rtl") else None,
                    "format": "", "indent": 0, "children": [entry[0] for entry in clean], "textFormat": 0, "textStyle": ""})
        text = "".join(entry[1] for entry in clean)
        has_image = any(entry[2] for entry in clean)
    elif kind in ("paragraph", "heading", "link"):
        children = node.get("children")
        if not isinstance(children, list) or len(children) > 2000:
            raise ValueError("Practice content has invalid children.")
        clean = [_sanitize_node(child, depth + 1) for child in children]
        out.update({"children": [entry[0] for entry in clean], "direction": node.get("direction") if node.get("direction") in ("ltr", "rtl") else None,
                    "format": "", "indent": 0})
        if kind == "heading":
            tag = node.get("tag")
            if tag not in ("h1", "h2", "h3"):
                raise ValueError("Practice content has an unsupported heading.")
            out["tag"] = tag
        if kind == "link":
            if not _safe_url(node.get("url")):
                raise ValueError("Practice links must use http or https URLs.")
            out.update({"url": node["url"], "target": None, "rel": None, "title": node.get("title") if isinstance(node.get("title"), str) else None})
        text = "".join(entry[1] for entry in clean)
        has_image = any(entry[2] for entry in clean)
    elif kind == "text":
        value = node.get("text")
        if not isinstance(value, str) or len(value) > 100_000:
            raise ValueError("Practice content has invalid text.")
        fmt = node.get("format", 0)
        if not isinstance(fmt, int) or fmt < 0 or fmt > 2047:
            raise ValueError("Practice content has invalid formatting.")
        out.update({"detail": node.get("detail", 0) if isinstance(node.get("detail", 0), int) else 0,
                    "format": fmt, "mode": node.get("mode", "normal") if node.get("mode", "normal") in ("normal", "token", "segmented") else "normal",
                    "style": node.get("style", "") if isinstance(node.get("style", ""), str) else "", "text": value})
        text = value
    elif kind == "linebreak":
        pass
    elif kind == "url-preview":
        if not _safe_url(node.get("url")):
            raise ValueError("URL previews must use http or https URLs.")
        title = node.get("title", "")
        collapsed = node.get("collapsed", False)
        if not isinstance(title, str) or len(title) > 300 or not isinstance(collapsed, bool):
            raise ValueError("Practice URL preview is malformed.")
        out.update({"url": node["url"], "title": title, "collapsed": collapsed})
        text = title or node["url"]
    elif kind == "image":
        if not _safe_url(node.get("src"), image=True):
            raise ValueError("Practice images must use an http or https URL or a small embedded raster image.")
        alt = node.get("altText", "")
        title = node.get("title", "")
        if not isinstance(alt, str) or len(alt) > 500 or not isinstance(title, str) or len(title) > 500:
            raise ValueError("Practice image text is too long.")
        out.update({"src": node["src"], "altText": alt, "title": title})
        has_image = True
    else:
        raise ValueError("Practice content contains an unsupported Lexical node.")
    return out, text, has_image


def create_practice(conn: sqlite3.Connection, profile, body: dict, parent_practice_id: str | None = None) -> dict:
    if not isinstance(body, dict):
        raise ValueError("Practice body must be a Lexical JSON object.")
    if not isinstance(body.get("root"), dict):
        raise ValueError("Practice body must contain a Lexical root.")
    clean_root, plain_text, has_image = _sanitize_node(body["root"])
    if clean_root.get("type") != "root":
        raise ValueError("Practice body must contain a Lexical root.")
    if not plain_text.strip() and not has_image:
        raise ValueError("Add text or an image before publishing.")
    serialized = json.dumps({"root": clean_root}, ensure_ascii=False, separators=(",", ":"))
    if len(serialized.encode("utf-8")) > 1_000_000:
        raise ValueError("Practice body is too large.")
    practice_id = str(uuid.uuid4())
    published_at = now_iso()
    conn.execute(
        "INSERT INTO practices(id, author_profile_id, body, published_at, updated_at, parent_practice_id) VALUES (?, ?, ?, ?, ?, ?)",
        (practice_id, profile["id"], serialized, published_at, published_at, parent_practice_id),
    )
    conn.commit()
    return get_practice(conn, practice_id)


def _practice_dto(row) -> dict:
    return {
        "id": row["id"],
        "body": json.loads(row["body"]),
        "published_at": row["published_at"],
        "updated_at": row["updated_at"],
        "permalink": "/#/practices/" + row["id"],
        "parent_practice_id": row["parent_practice_id"],
        "parent_permalink": "/#/practices/" + row["parent_practice_id"] if row["parent_practice_id"] else None,
        "author": {
            "id": row["author_id"],
            "display_name": row["display_name"] or "Open Practices contributor",
            "picture_url": row["picture_url"],
        },
    }


def get_practice(conn: sqlite3.Connection, practice_id: str) -> dict | None:
    row = conn.execute(
        """SELECT p.*, a.id AS author_id, a.display_name, a.picture_url
           FROM practices p JOIN profiles a ON a.id=p.author_profile_id WHERE p.id=?""",
        (practice_id,),
    ).fetchone()
    return _practice_dto(row) if row else None


def _reply_dto(row) -> dict:
    return {
        "id": row["id"], "practice_id": row["practice_id"], "body": json.loads(row["body"]),
        "published_at": row["published_at"], "updated_at": row["updated_at"],
        "permalink": "/#/practices/" + row["practice_id"] + "?reply=" + row["id"],
        "reply_to_id": row["reply_to_id"],
        "author": {"id": row["author_id"], "display_name": row["display_name"] or "Open Practices contributor", "picture_url": row["picture_url"]},
    }


def create_reply(conn: sqlite3.Connection, profile, practice_id: str, body: dict, reply_to_id: str | None = None) -> dict:
    if not isinstance(body, dict) or not isinstance(body.get("root"), dict):
        raise ValueError("Reply body must contain a Lexical root.")
    clean_root, plain_text, has_image = _sanitize_node(body["root"])
    if clean_root.get("type") != "root":
        raise ValueError("Reply body must contain a Lexical root.")
    if not plain_text.strip() and not has_image:
        raise ValueError("Add text or an image before replying.")
    serialized = json.dumps({"root": clean_root}, ensure_ascii=False, separators=(",", ":"))
    if len(serialized.encode("utf-8")) > 1_000_000:
        raise ValueError("Reply body is too large.")
    reply_id, published_at = str(uuid.uuid4()), now_iso()
    conn.execute("INSERT INTO practice_replies(id, practice_id, author_profile_id, body, published_at, updated_at, reply_to_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (reply_id, practice_id, profile["id"], serialized, published_at, published_at, reply_to_id))
    conn.commit()
    return get_reply(conn, reply_id)


def get_reply(conn: sqlite3.Connection, reply_id: str) -> dict | None:
    row = conn.execute("""SELECT r.*, a.id AS author_id, a.display_name, a.picture_url FROM practice_replies r
                         JOIN profiles a ON a.id=r.author_profile_id WHERE r.id=?""", (reply_id,)).fetchone()
    return _reply_dto(row) if row else None


def list_replies(conn: sqlite3.Connection, practice_id: str) -> list[dict]:
    rows = conn.execute("""SELECT r.*, a.id AS author_id, a.display_name, a.picture_url FROM practice_replies r
                         JOIN profiles a ON a.id=r.author_profile_id WHERE r.practice_id=?
                         ORDER BY r.published_at, r.id""", (practice_id,)).fetchall()
    return [_reply_dto(row) for row in rows]


def list_children(conn: sqlite3.Connection, practice_id: str) -> list[dict]:
    rows = conn.execute("""SELECT p.*, a.id AS author_id, a.display_name, a.picture_url FROM practices p
                         JOIN profiles a ON a.id=p.author_profile_id WHERE p.parent_practice_id=?
                         ORDER BY p.published_at DESC, p.id DESC""", (practice_id,)).fetchall()
    return [_practice_dto(row) for row in rows]


def list_practices(conn: sqlite3.Connection, limit: int = 20, before: str | None = None) -> tuple[list[dict], bool]:
    limit = max(1, min(int(limit), 100))
    where, params = ("WHERE p.published_at < ?", [before]) if before else ("", [])
    rows = conn.execute(
        f"""SELECT p.*, a.id AS author_id, a.display_name, a.picture_url
            FROM practices p JOIN profiles a ON a.id=p.author_profile_id {where}
            ORDER BY p.published_at DESC, p.id DESC LIMIT ?""",
        (*params, limit + 1),
    ).fetchall()
    return [_practice_dto(row) for row in rows[:limit]], len(rows) > limit
