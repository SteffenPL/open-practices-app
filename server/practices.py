"""Practice persistence and JSON serialization."""
from __future__ import annotations

import json
import sqlite3
import uuid
import base64
import binascii
import re
from datetime import datetime, timezone
from urllib.parse import urlparse


MAX_IMAGE_BYTES = 3_000_000
MAX_DOCUMENT_BYTES = 10_000_000  # Includes base64-encoded attachments.


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _safe_url(value: object, image: bool = False) -> bool:
    if not isinstance(value, str):
        return False
    if image and value.startswith("data:image/"):
        if len(value) > 4 * ((MAX_IMAGE_BYTES + 2) // 3) + len("data:image/jpeg;base64,"):
            return False
        mime, separator, encoded = value.partition(",")
        if not separator or mime not in ("data:image/png;base64", "data:image/jpeg;base64", "data:image/gif;base64", "data:image/webp;base64"):
            return False
        try:
            data = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError):
            return False
        if len(data) > MAX_IMAGE_BYTES:
            return False
        return ((mime.endswith("png;base64") and data.startswith(b"\x89PNG\r\n\x1a\n"))
                or (mime.endswith("jpeg;base64") and data.startswith(b"\xff\xd8\xff"))
                or (mime.endswith("gif;base64") and data.startswith((b"GIF87a", b"GIF89a")))
                or (mime.endswith("webp;base64") and len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"))
    if len(value) > 4096:
        return False
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc) and not parsed.username and not parsed.password


def _safe_link(value: object, mention: bool = False) -> bool:
    if _safe_url(value):
        return True
    if not mention or not isinstance(value, str):
        return False
    return bool(
        re.fullmatch(r"/#/profile/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}", value)
        or re.fullmatch(r"/artifacts/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}", value)
    )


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
        if sum(entry[0]["type"] == "url-gallery" for entry in clean) > 1:
            raise ValueError("Practice content has more than one link gallery.")
        out.update({"direction": node.get("direction") if node.get("direction") in ("ltr", "rtl") else None,
                    "format": "", "indent": 0, "children": [entry[0] for entry in clean], "textFormat": 0, "textStyle": ""})
        text = "".join(entry[1] for entry in clean)
        has_image = any(entry[2] for entry in clean)
    elif kind in ("paragraph", "heading", "link", "autolink", "quote", "list", "listitem", "code"):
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
        if kind == "list":
            list_type = node.get("listType", "bullet")
            if list_type not in ("bullet", "number"):
                raise ValueError("Practice content has an unsupported list.")
            start = node.get("start", 1)
            if not isinstance(start, int) or start < 1:
                raise ValueError("Practice content has an invalid list start.")
            out.update({"listType": list_type, "start": start, "tag": "ol" if list_type == "number" else "ul"})
        if kind == "listitem":
            value = node.get("value", 1)
            if not isinstance(value, int) or value < 1:
                raise ValueError("Practice content has an invalid list item.")
            out["value"] = value
            if isinstance(node.get("checked"), bool):
                out["checked"] = node["checked"]
        if kind == "code":
            language, theme = node.get("language", ""), node.get("theme", "")
            if not isinstance(language, str) or len(language) > 100 or not isinstance(theme, str) or len(theme) > 100:
                raise ValueError("Practice code block is malformed.")
            out.update({"language": language, "theme": theme})
        if kind in ("link", "autolink"):
            if not _safe_link(node.get("url"), mention=kind == "link"):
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
                    "format": fmt & 31, "mode": node.get("mode", "normal") if node.get("mode", "normal") in ("normal", "token", "segmented") else "normal",
                    "style": "", "text": value})
        text = value
    elif kind == "linebreak":
        pass
    elif kind == "tab":
        text = "\t"
    elif kind == "horizontalrule":
        pass
    elif kind == "url-gallery":
        if depth != 1:
            raise ValueError("Link gallery metadata belongs at the document root.")
        removed = node.get("removedUrls", [])
        if not isinstance(removed, list) or len(removed) > 500 or any(not _safe_url(url) for url in removed):
            raise ValueError("Practice URL gallery is malformed.")
        out["removedUrls"] = list(dict.fromkeys(removed))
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


def create_practice(conn: sqlite3.Connection, profile, body: dict, parent_practice_id: str | None = None, actor=None, subject_artifact_id: str | None = None, agents="[]", kind="practice") -> dict:
    if kind not in ("practice", "question"):
        raise ValueError("Choose Practice or Question.")
    serialized = validate_body(body, "Practice")
    practice_id = str(uuid.uuid4())
    published_at = now_iso()
    conn.execute(
        "INSERT INTO practices(id, author_profile_id, body, published_at, updated_at, parent_practice_id, author_actor_type, author_bot_id, subject_artifact_id, agents, kind) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (practice_id, profile["id"], serialized, published_at, published_at, parent_practice_id,
         "bot" if actor and actor.get("actor_type") == "bot" else "human", actor.get("bot_id") if actor and actor.get("actor_type") == "bot" else None, subject_artifact_id, agents, kind),
    )
    return get_practice(conn, practice_id)


def validate_body(body: dict, label: str) -> str:
    if not isinstance(body, dict) or not isinstance(body.get("root"), dict):
        raise ValueError(f"{label} body must contain a Lexical root.")
    clean_root, plain_text, has_image = _sanitize_node(body["root"])
    if clean_root.get("type") != "root":
        raise ValueError(f"{label} body must contain a Lexical root.")
    if not plain_text.strip() and not has_image:
        raise ValueError(f"Add text or an image before {('publishing' if label == 'Practice' else 'replying')}.")
    serialized = json.dumps({"root": clean_root}, ensure_ascii=False, separators=(",", ":"))
    if len(serialized.encode("utf-8")) > MAX_DOCUMENT_BYTES:
        raise ValueError(f"{label} body is too large.")
    return serialized


def _actor_dto(row, prefix: str) -> dict | None:
    actor_type = row[f"{prefix}_actor_type"] if f"{prefix}_actor_type" in row.keys() else None
    if actor_type is None and prefix == "author":
        actor_type = "human"
    if actor_type is None:
        return None
    profile_id = row[f"{prefix}_profile_id"] if f"{prefix}_profile_id" in row.keys() else row["author_id"]
    if actor_type == "bot" and row[f"{prefix}_bot_id"]:
        return {"type": "bot", "is_bot": True, "id": profile_id, "profile_url": f"/#/profile/{profile_id}",
                "bot_id": row[f"{prefix}_bot_id"], "display_name": row[f"{prefix}_bot_name"] or "Bot",
                "picture_url": row[f"{prefix}_bot_picture"], "owner": {"id": profile_id,
                "display_name": row[f"{prefix}_owner_name"] or "Open Practices contributor",
                "picture_url": row[f"{prefix}_owner_picture"], "profile_url": f"/#/profile/{profile_id}"}}
    return {"type": "human", "is_bot": False, "id": profile_id,
            "display_name": row[f"{prefix}_name"] or "Open Practices contributor",
            "picture_url": row[f"{prefix}_picture"], "profile_url": f"/#/profile/{profile_id}"}


def _attribution_select(table_alias: str, profile_alias: str) -> str:
    return f"""{table_alias}.author_actor_type, {table_alias}.author_bot_id,
        author_bot.name AS author_bot_name, author_bot.picture_url AS author_bot_picture,
        {profile_alias}.display_name AS author_name, {profile_alias}.picture_url AS author_picture,
        {profile_alias}.display_name AS author_owner_name, {profile_alias}.picture_url AS author_owner_picture,
        {table_alias}.editor_actor_type, {table_alias}.editor_bot_id, {table_alias}.editor_profile_id,
        editor_bot.name AS editor_bot_name, editor_bot.picture_url AS editor_bot_picture,
        editor_profile.display_name AS editor_owner_name, editor_profile.picture_url AS editor_owner_picture,
        editor_profile.display_name AS editor_name, editor_profile.picture_url AS editor_picture"""


def _attribution_joins(table_alias: str) -> str:
    return f"LEFT JOIN bots author_bot ON author_bot.id={table_alias}.author_bot_id LEFT JOIN bots editor_bot ON editor_bot.id={table_alias}.editor_bot_id LEFT JOIN profiles editor_profile ON editor_profile.id={table_alias}.editor_profile_id"


def _accepted_answer_select() -> str:
    visible = """AND ((aa.answer_kind='comment' AND EXISTS (
                    SELECT 1 FROM practice_replies accepted_comment
                    WHERE accepted_comment.id=aa.answer_id AND accepted_comment.practice_id=p.id AND accepted_comment.deleted_at IS NULL))
                OR (aa.answer_kind='practice' AND EXISTS (
                    SELECT 1 FROM practices accepted_practice
                    WHERE accepted_practice.id=aa.answer_id AND accepted_practice.parent_practice_id=p.id AND accepted_practice.deleted_at IS NULL)))"""
    return f"""(SELECT aa.answer_kind FROM practice_accepted_answers aa WHERE aa.practice_id=p.id {visible}) AS accepted_answer_kind,
              (SELECT aa.answer_id FROM practice_accepted_answers aa WHERE aa.practice_id=p.id {visible}) AS accepted_answer_id"""


def _store_accepted_answer(conn, question_id, answer_kind, answer_id):
    conn.execute("""INSERT INTO practice_accepted_answers(practice_id,answer_kind,answer_id) VALUES (?,?,?)
        ON CONFLICT(practice_id) DO UPDATE SET answer_kind=excluded.answer_kind, answer_id=excluded.answer_id""",
        (question_id, answer_kind, answer_id))


def _practice_dto(row) -> dict:
    author, editor = _actor_dto(row, "author"), _actor_dto(row, "editor")
    if editor and author and (editor.get("type"), editor.get("bot_id"), editor.get("id")) == (author.get("type"), author.get("bot_id"), author.get("id")):
        editor = None
    subject_id = row["subject_artifact_id"] if "subject_artifact_id" in row.keys() else None
    subject = ({"id": subject_id, "title": row["subject_title"] or "Artifact",
                "permalink": f"/artifacts/{subject_id}", "removed": row["subject_deleted_at"] is not None,
                "category": row["subject_category"] if "subject_category" in row.keys() else None}
               if subject_id else None)
    return {
        "id": row["id"],
        "kind": row["kind"] if "kind" in row.keys() else "practice",
        "body": json.loads(row["body"]) if row["deleted_at"] is None and row["body"] else None,
        "agents": json.loads(row["agents"]) if row["deleted_at"] is None else [],
        "edit_until": None,
        "published_at": row["published_at"],
        "updated_at": row["updated_at"],
        "reply_count": row["reply_count"] if "reply_count" in row.keys() else 0,
        "permalink": "/#/practices/" + row["id"],
        "parent_practice_id": row["parent_practice_id"],
        "parent_permalink": "/#/practices/" + row["parent_practice_id"] if row["parent_practice_id"] else None,
        "accepted_answer": ({"kind": row["accepted_answer_kind"], "id": row["accepted_answer_id"]}
                            if "accepted_answer_kind" in row.keys() and row["accepted_answer_kind"] else None),
        "subject": subject,
        "deleted": row["deleted_at"] is not None,
        "deleted_at": row["deleted_at"],
        "author": author, "editor": editor,
    }


def practices_with_bundle_links(conn, rows):
    items = [_practice_dto(row) for row in rows]
    links = {item["id"]: [] for item in items if not item["deleted"]}
    if links:
        marks = ",".join("?" for _ in links)
        for row in conn.execute(f"""SELECT bp.practice_id,a.id,a.title FROM bundle_practices bp
            JOIN artifacts a ON a.id=bp.bundle_id WHERE bp.practice_id IN ({marks})
            AND a.deleted_at IS NULL ORDER BY a.created_at DESC,a.id""", tuple(links)):
            links[row["practice_id"]].append({"id":row["id"], "title":row["title"], "permalink":"/artifacts/"+row["id"]})
    for item in items:
        item["bundle_links"] = links.get(item["id"], [])
    return items


def get_practice(conn: sqlite3.Connection, practice_id: str) -> dict | None:
    row = conn.execute(
        f"""SELECT p.*, a.id AS author_id, a.display_name, a.picture_url, subj.title AS subject_title, subj.deleted_at AS subject_deleted_at, subj.category AS subject_category,
                  (SELECT COUNT(*) FROM practice_replies r WHERE r.practice_id=p.id) AS reply_count,
                  {_accepted_answer_select()},
                  {_attribution_select('p', 'a')}
           FROM practices p JOIN profiles a ON a.id=p.author_profile_id LEFT JOIN artifacts subj ON subj.id=p.subject_artifact_id {_attribution_joins('p')} WHERE p.id=?""",
        (practice_id,),
    ).fetchone()
    return practices_with_bundle_links(conn, [row])[0] if row else None


def _reply_dto(row) -> dict:
    author, editor = _actor_dto(row, "author"), _actor_dto(row, "editor")
    if editor and author and (editor.get("type"), editor.get("bot_id"), editor.get("id")) == (author.get("type"), author.get("bot_id"), author.get("id")):
        editor = None
    artifact_id = row["artifact_id"]
    parent = artifact_id or row["practice_id"]
    route = "artifacts" if artifact_id else "practices"
    return {
        "id": row["id"], "practice_id": row["practice_id"], "artifact_id": artifact_id, "body": json.loads(row["body"]) if row["deleted_at"] is None and row["body"] else None,
        "edit_until": None,
        "published_at": row["published_at"], "updated_at": row["updated_at"],
        "permalink": f"/#/{route}/{parent}?reply={row['id']}" if parent else None,
        "reply_to_id": row["reply_to_id"],
        "deleted": row["deleted_at"] is not None,
        "deleted_at": row["deleted_at"],
        "author": author, "editor": editor,
    }


def create_reply(conn: sqlite3.Connection, profile, practice_id: str, body: dict, reply_to_id: str | None = None, actor=None, *, artifact=False) -> dict:
    serialized = validate_body(body, "Comment")
    reply_id, published_at = str(uuid.uuid4()), now_iso()
    parent_column = "artifact_id" if artifact else "practice_id"
    conn.execute(f"INSERT INTO practice_replies(id, {parent_column}, author_profile_id, body, published_at, updated_at, reply_to_id, author_actor_type, author_bot_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (reply_id, practice_id, profile["id"], serialized, published_at, published_at, reply_to_id,
                  "bot" if actor and actor.get("actor_type") == "bot" else "human", actor.get("bot_id") if actor and actor.get("actor_type") == "bot" else None))
    return get_reply(conn, reply_id)


def get_reply(conn: sqlite3.Connection, reply_id: str) -> dict | None:
    row = conn.execute(f"""SELECT r.*, a.id AS author_id, a.display_name, a.picture_url, {_attribution_select('r', 'a')}
                         FROM practice_replies r JOIN profiles a ON a.id=r.author_profile_id {_attribution_joins('r')} WHERE r.id=?""", (reply_id,)).fetchone()
    return _reply_dto(row) if row else None


def list_replies(conn: sqlite3.Connection, practice_id: str, *, artifact=False) -> list[dict]:
    parent_column = "artifact_id" if artifact else "practice_id"
    rows = conn.execute(f"""SELECT r.*, a.id AS author_id, a.display_name, a.picture_url, {_attribution_select('r', 'a')}
                         FROM practice_replies r JOIN profiles a ON a.id=r.author_profile_id {_attribution_joins('r')} WHERE r.{parent_column}=?
                         ORDER BY r.published_at, r.id""", (practice_id,)).fetchall()
    return [_reply_dto(row) for row in rows]


def list_children(conn: sqlite3.Connection, practice_id: str) -> list[dict]:
    rows = conn.execute(f"""SELECT p.*, a.id AS author_id, a.display_name, a.picture_url, subj.title AS subject_title, subj.deleted_at AS subject_deleted_at, subj.category AS subject_category,
                         (SELECT COUNT(*) FROM practice_replies r WHERE r.practice_id=p.id) AS reply_count,
                         {_accepted_answer_select()},
                         {_attribution_select('p', 'a')}
                         FROM practices p JOIN profiles a ON a.id=p.author_profile_id LEFT JOIN artifacts subj ON subj.id=p.subject_artifact_id {_attribution_joins('p')} WHERE p.parent_practice_id=? AND p.deleted_at IS NULL
                         ORDER BY p.published_at DESC, p.id DESC""", (practice_id,)).fetchall()
    return practices_with_bundle_links(conn, rows)


def list_practices(conn: sqlite3.Connection, limit: int = 20, before: str | None = None, before_id: str | None = None, kind: str | None = None) -> tuple[list[dict], bool]:
    limit = max(1, min(int(limit), 100))
    where, params = ("WHERE p.published_at < ? AND p.deleted_at IS NULL", [before]) if before else ("WHERE p.deleted_at IS NULL", [])
    if before and before_id:
        where, params = "WHERE p.deleted_at IS NULL AND (p.published_at, p.id) < (?, ?)", [before, before_id]
    if kind in ("practice", "question"):
        where += (" AND" if "WHERE" in where else "WHERE") + " p.kind=?"
        params.append(kind)
    rows = conn.execute(
        f"""SELECT p.*, a.id AS author_id, a.display_name, a.picture_url, subj.title AS subject_title, subj.deleted_at AS subject_deleted_at, subj.category AS subject_category,
            (SELECT COUNT(*) FROM practice_replies r WHERE r.practice_id=p.id) AS reply_count,
            {_accepted_answer_select()},
            {_attribution_select('p', 'a')}
            FROM practices p JOIN profiles a ON a.id=p.author_profile_id LEFT JOIN artifacts subj ON subj.id=p.subject_artifact_id {_attribution_joins('p')} {where}
            ORDER BY p.published_at DESC, p.id DESC LIMIT ?""",
        (*params, limit + 1),
    ).fetchall()
    return practices_with_bundle_links(conn, rows[:limit]), len(rows) > limit


def _writable_profiles(conn, profile_id, actor):
    from server.groups import member_ids
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    return [profile_id] if actor else member_ids(conn, profile_id)


def update_contribution(conn: sqlite3.Connection, kind: str, item_id: str, owner_id: str, body: dict, actor=None, agents=None) -> tuple[int, dict | None]:
    """Atomically update an owner contribution without changing its publication time."""
    if kind not in ("practice", "reply"):
        raise ValueError("Unknown contribution type.")
    table, fetch, key = ("practices", get_practice, "id") if kind == "practice" else ("practice_replies", get_reply, "id")
    owner_column = "author_profile_id"
    owners = _writable_profiles(conn, owner_id, actor)
    row = conn.execute(f"SELECT {owner_column}, deleted_at FROM {table} WHERE {key}=?", (item_id,)).fetchone()
    if row is None or row[owner_column] not in owners:
        return 404, None
    if row["deleted_at"] is not None:
        return 404, None
    serialized = validate_body(body, "Practice" if kind == "practice" else "Comment")
    updated = now_iso()
    cursor = conn.execute(
        f"UPDATE {table} SET body=?, updated_at=?, editor_actor_type=?, editor_bot_id=?, editor_profile_id=? WHERE {key}=? AND {owner_column}=? AND deleted_at IS NULL",
        (serialized, updated, "bot" if actor and actor.get("actor_type") == "bot" else "human",
         actor.get("bot_id") if actor and actor.get("actor_type") == "bot" else None,
         owner_id, item_id, row["author_profile_id"]),
    )
    if cursor.rowcount != 1:
        return 404, None
    if kind == "practice" and agents is not None:
        conn.execute("UPDATE practices SET agents=? WHERE id=?", (agents, item_id))
    return 200, fetch(conn, item_id)


def delete_contribution(conn: sqlite3.Connection, kind: str, item_id: str, owner_id: str, actor=None) -> int:
    if kind not in ("practice", "reply"):
        raise ValueError("Unknown contribution type.")
    table = "practices" if kind == "practice" else "practice_replies"
    owners = _writable_profiles(conn, owner_id, actor)
    row = conn.execute(f"SELECT author_profile_id, deleted_at FROM {table} WHERE id=?", (item_id,)).fetchone()
    if row is None or row["author_profile_id"] not in owners:
        return 404
    if row["deleted_at"] is not None:
        return 204
    stamp = now_iso()
    if kind == "practice":
        conn.execute("DELETE FROM practice_accepted_answers WHERE practice_id=? OR (answer_kind='practice' AND answer_id=?)", (item_id, item_id))
    else:
        conn.execute("DELETE FROM practice_accepted_answers WHERE answer_kind='comment' AND answer_id=?", (item_id,))
    conn.execute(f"UPDATE {table} SET body='{{}}', deleted_at=?, updated_at=?, editor_actor_type=?, editor_bot_id=?, editor_profile_id=? WHERE id=? AND author_profile_id=? AND deleted_at IS NULL",
                 (stamp, stamp, "bot" if actor and actor.get("actor_type") == "bot" else "human",
                  actor.get("bot_id") if actor and actor.get("actor_type") == "bot" else None,
                  owner_id, item_id, row["author_profile_id"]))
    return 204


def set_accepted_answer(conn: sqlite3.Connection, question_id: str, owner_id: str, answer_kind: str | None, answer_id: str | None, actor=None) -> tuple[int, dict | None]:
    """Set or clear the one accepted answer for a Question owned by this profile."""
    owners = _writable_profiles(conn, owner_id, actor)
    question = conn.execute("SELECT author_profile_id, kind, deleted_at FROM practices WHERE id=?", (question_id,)).fetchone()
    if question is None or question["author_profile_id"] not in owners or question["kind"] != "question" or question["deleted_at"] is not None:
        return 404, None
    if answer_kind is None and answer_id is None:
        conn.execute("DELETE FROM practice_accepted_answers WHERE practice_id=?", (question_id,))
    elif answer_kind == "comment" and isinstance(answer_id, str):
        target = conn.execute("SELECT 1 FROM practice_replies WHERE id=? AND practice_id=? AND deleted_at IS NULL", (answer_id, question_id)).fetchone()
        if target is None:
            return 404, None
        _store_accepted_answer(conn, question_id, answer_kind, answer_id)
    elif answer_kind == "practice" and isinstance(answer_id, str):
        target = conn.execute("SELECT 1 FROM practices WHERE id=? AND parent_practice_id=? AND deleted_at IS NULL", (answer_id, question_id)).fetchone()
        if target is None:
            return 404, None
        _store_accepted_answer(conn, question_id, answer_kind, answer_id)
    else:
        raise ValueError("Choose a comment or Practice reply, or clear the accepted answer.")
    return 200, get_practice(conn, question_id)["accepted_answer"]
