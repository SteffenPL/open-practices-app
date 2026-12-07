"""Practice persistence and JSON serialization."""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _plain_text(node) -> str:
    if isinstance(node, dict):
        return str(node.get("text", "")) + "".join(_plain_text(child) for child in node.get("children", []))
    if isinstance(node, list):
        return "".join(_plain_text(child) for child in node)
    return ""


def create_practice(conn: sqlite3.Connection, profile, body: dict, parent_practice_id: str | None = None) -> dict:
    if not isinstance(body, dict):
        raise ValueError("Practice body must be a Lexical JSON object.")
    if not isinstance(body.get("root"), dict):
        raise ValueError("Practice body must contain a Lexical root.")
    if not _plain_text(body["root"]).strip():
        raise ValueError("Write something before publishing.")
    serialized = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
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
    if not isinstance(body, dict) or not isinstance(body.get("root"), dict) or not _plain_text(body.get("root")).strip():
        raise ValueError("Write something before replying.")
    serialized = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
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


def list_practices(conn: sqlite3.Connection, limit: int = 20, before: str | None = None, before_id: str | None = None) -> tuple[list[dict], bool]:
    limit = max(1, min(int(limit), 100))
    where, params = ("WHERE p.published_at < ?", [before]) if before else ("", [])
    if before and before_id:
        where, params = "WHERE (p.published_at, p.id) < (?, ?)", [before, before_id]
    rows = conn.execute(
        f"""SELECT p.*, a.id AS author_id, a.display_name, a.picture_url
            FROM practices p JOIN profiles a ON a.id=p.author_profile_id {where}
            ORDER BY p.published_at DESC, p.id DESC LIMIT ?""",
        (*params, limit + 1),
    ).fetchall()
    return [_practice_dto(row) for row in rows[:limit]], len(rows) > limit
