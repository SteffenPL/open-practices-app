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


def create_practice(conn: sqlite3.Connection, profile, body: dict) -> dict:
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
        "INSERT INTO practices(id, author_profile_id, body, published_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (practice_id, profile["id"], serialized, published_at, published_at),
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
