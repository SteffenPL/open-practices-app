"""Practice persistence and JSON serialization."""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _plain_text(node) -> str:
    if isinstance(node, dict):
        return str(node.get("text", "")) + "".join(_plain_text(child) for child in node.get("children", []))
    if isinstance(node, list):
        return "".join(_plain_text(child) for child in node)
    return ""


def create_practice(conn: sqlite3.Connection, profile, body: dict, parent_practice_id: str | None = None) -> dict:
    serialized = validate_body(body, "Practice")
    practice_id = str(uuid.uuid4())
    published_at = now_iso()
    conn.execute(
        "INSERT INTO practices(id, author_profile_id, body, published_at, updated_at, parent_practice_id) VALUES (?, ?, ?, ?, ?, ?)",
        (practice_id, profile["id"], serialized, published_at, published_at, parent_practice_id),
    )
    conn.commit()
    return get_practice(conn, practice_id)


def validate_body(body: dict, label: str) -> str:
    if not isinstance(body, dict) or not isinstance(body.get("root"), dict):
        raise ValueError(f"{label} body must contain a Lexical root.")
    if not _plain_text(body["root"]).strip():
        raise ValueError(f"Write something before {('publishing' if label == 'Practice' else 'replying')}.")
    serialized = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    if len(serialized.encode("utf-8")) > 1_000_000:
        raise ValueError(f"{label} body is too large.")
    return serialized


def _practice_dto(row) -> dict:
    return {
        "id": row["id"],
        "body": json.loads(row["body"]) if row["body"] else None,
        "published_at": row["published_at"],
        "updated_at": row["updated_at"],
        "permalink": "/#/practices/" + row["id"],
        "parent_practice_id": row["parent_practice_id"],
        "parent_permalink": "/#/practices/" + row["parent_practice_id"] if row["parent_practice_id"] else None,
        "deleted": row["deleted_at"] is not None,
        "deleted_at": row["deleted_at"],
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
        "id": row["id"], "practice_id": row["practice_id"], "body": json.loads(row["body"]) if row["body"] else None,
        "published_at": row["published_at"], "updated_at": row["updated_at"],
        "permalink": "/#/practices/" + row["practice_id"] + "?reply=" + row["id"],
        "reply_to_id": row["reply_to_id"],
        "deleted": row["deleted_at"] is not None,
        "deleted_at": row["deleted_at"],
        "author": {"id": row["author_id"], "display_name": row["display_name"] or "Open Practices contributor", "picture_url": row["picture_url"]},
    }


def create_reply(conn: sqlite3.Connection, profile, practice_id: str, body: dict, reply_to_id: str | None = None) -> dict:
    serialized = validate_body(body, "Reply")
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
                         JOIN profiles a ON a.id=p.author_profile_id WHERE p.parent_practice_id=? AND p.deleted_at IS NULL
                         ORDER BY p.published_at DESC, p.id DESC""", (practice_id,)).fetchall()
    return [_practice_dto(row) for row in rows]


def list_practices(conn: sqlite3.Connection, limit: int = 20, before: str | None = None, before_id: str | None = None) -> tuple[list[dict], bool]:
    limit = max(1, min(int(limit), 100))
    where, params = ("WHERE p.published_at < ? AND p.deleted_at IS NULL", [before]) if before else ("WHERE p.deleted_at IS NULL", [])
    if before and before_id:
        where, params = "WHERE p.deleted_at IS NULL AND (p.published_at, p.id) < (?, ?)", [before, before_id]
    rows = conn.execute(
        f"""SELECT p.*, a.id AS author_id, a.display_name, a.picture_url
            FROM practices p JOIN profiles a ON a.id=p.author_profile_id {where}
            ORDER BY p.published_at DESC, p.id DESC LIMIT ?""",
        (*params, limit + 1),
    ).fetchall()
    return [_practice_dto(row) for row in rows[:limit]], len(rows) > limit


def update_contribution(conn: sqlite3.Connection, kind: str, item_id: str, owner_id: str, body: dict) -> tuple[int, dict | None]:
    """Atomically update an owner contribution before its original one-hour deadline."""
    if kind not in ("practice", "reply"):
        raise ValueError("Unknown contribution type.")
    table, fetch, key = ("practices", get_practice, "id") if kind == "practice" else ("practice_replies", get_reply, "id")
    owner_column = "author_profile_id"
    row = conn.execute(f"SELECT {owner_column}, published_at, deleted_at FROM {table} WHERE {key}=?", (item_id,)).fetchone()
    if row is None or row[owner_column] != owner_id:
        return 404, None
    if row["deleted_at"] is not None:
        return 404, None
    serialized = validate_body(body, "Practice" if kind == "practice" else "Reply")
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(timespec="microseconds").replace("+00:00", "Z")
    updated = now_iso()
    cursor = conn.execute(
        f"UPDATE {table} SET body=?, updated_at=? WHERE {key}=? AND {owner_column}=? AND deleted_at IS NULL AND julianday(published_at)>julianday(?)",
        (serialized, updated, item_id, owner_id, cutoff),
    )
    if cursor.rowcount != 1:
        return 409, None
    conn.commit()
    return 200, fetch(conn, item_id)


def delete_contribution(conn: sqlite3.Connection, kind: str, item_id: str, owner_id: str) -> int:
    if kind not in ("practice", "reply"):
        raise ValueError("Unknown contribution type.")
    table = "practices" if kind == "practice" else "practice_replies"
    row = conn.execute(f"SELECT author_profile_id, deleted_at FROM {table} WHERE id=?", (item_id,)).fetchone()
    if row is None or row["author_profile_id"] != owner_id:
        return 404
    if row["deleted_at"] is not None:
        return 204
    conn.execute(f"UPDATE {table} SET body='{{}}', deleted_at=?, updated_at=? WHERE id=? AND author_profile_id=? AND deleted_at IS NULL",
                 (now_iso(), now_iso(), item_id, owner_id))
    conn.commit()
    return 204
