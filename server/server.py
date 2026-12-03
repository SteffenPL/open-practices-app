"""Read-only HTTP server for the static Open Practices application.

Only explicitly projected public records are returned. SQLite is opened in
read-only mode and writes are rejected at the HTTP boundary.
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DIST_DIR = Path(os.environ.get("APP_DIST_DIR", ROOT / "dist")).resolve()
DB_PATH = Path(os.environ.get("SQLITE_DB_PATH", ROOT / "data" / "app.sqlite")).resolve()
UUID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")

# These are the only columns allowed to cross the public API boundary.
PRACTICE_FIELDS = ("id", "author_id", "title", "body", "image_path", "source_url",
                   "published_at", "last_significant_at", "updated_at", "mention_format", "install_overrides")
PROFILE_FIELDS = ("id", "display_name", "avatar_url")
ELEMENT_FIELDS = ("id", "practice_id", "position", "name", "description", "require_options", "reject_options")
OPTION_FIELDS = ("id", "element_id", "position", "name", "description", "tool_id")
TOOL_FIELDS = ("id", "apm_id", "repo_url", "name", "description", "slug", "website_url", "install_command",
               "install_commands", "updated_at", "merged_into", "urls", "name_aliases", "commands")
MENTION_FIELDS = ("practice_id", "position", "tool_id", "token")
SETUP_FIELDS = ("practice_id", "tool_id", "install_command", "notes")
JSON_FIELDS = {"require_options", "reject_options", "install_overrides", "install_commands", "urls", "name_aliases", "commands"}


def db_connect() -> sqlite3.Connection:
    # URI mode=ro and query_only provide defense in depth if future routes
    # accidentally attempt a mutation.
    source = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=5)
    source.row_factory = sqlite3.Row
    has_rows = source.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='source_rows'").fetchone()
    if not has_rows:
        source.execute("PRAGMA query_only=ON")
        return source

    # Migration snapshot format stores whole source records as JSON. Materialize
    # only tables used by the public projection in a private in-memory database.
    allowed_tables = {"practices", "profiles", "elements", "options", "tools",
                      "practice_tool_setups", "practice_tool_mentions"}
    memory = sqlite3.connect(":memory:")
    memory.row_factory = sqlite3.Row
    for table in allowed_tables:
        records = source.execute(
            "SELECT row_json FROM source_rows WHERE source_table=? ORDER BY ordinal", (table,)
        ).fetchall()
        objects = []
        columns = set()
        for record in records:
            value = json.loads(record["row_json"])
            if isinstance(value, dict):
                objects.append(value)
                columns.update(value.keys())
        if not columns:
            continue
        names = sorted(columns)
        quoted = ",".join('"' + name.replace('"', '""') + '"' for name in names)
        memory.execute(f'CREATE TABLE "{table}" ({quoted})')
        marks = ",".join("?" for _ in names)
        sql = f'INSERT INTO "{table}" ({quoted}) VALUES ({marks})'
        memory.executemany(sql, [tuple(
            json.dumps(obj.get(name), separators=(",", ":")) if isinstance(obj.get(name), (list, dict))
            else obj.get(name) for name in names
        ) for obj in objects])
    source.close()
    memory.execute("PRAGMA query_only=ON")
    return memory


@contextmanager
def database():
    conn = db_connect()
    try:
        yield conn
    finally:
        conn.close()


def table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    # Table names are internal constants, never request input.
    try:
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    except sqlite3.Error:
        return set()


def row_dict(row: sqlite3.Row | None, allow: tuple[str, ...]) -> dict | None:
    if row is None:
        return None
    result = {}
    for name in allow:
        try:
            value = row[name]
        except (IndexError, KeyError):
            continue
        if name in JSON_FIELDS and isinstance(value, str):
            try:
                value = json.loads(value)
            except (json.JSONDecodeError, TypeError):
                pass
        result[name] = value
    return result


def select_by_id(conn, table, id_value, allowed):
    cols = table_columns(conn, table)
    if "id" not in cols:
        return None
    row = conn.execute(f'SELECT * FROM "{table}" WHERE id=? LIMIT 1', (id_value,)).fetchone()
    return row_dict(row, allowed)


def tool_public(conn, tool_id):
    return select_by_id(conn, "tools", tool_id, TOOL_FIELDS)


def practice_detail(conn, practice_id):
    cols = table_columns(conn, "practices")
    if "id" not in cols:
        return None
    row = conn.execute("SELECT * FROM practices WHERE id=? AND published_at IS NOT NULL AND datetime(published_at)<=CURRENT_TIMESTAMP LIMIT 1", (practice_id,)).fetchone()
    practice = row_dict(row, PRACTICE_FIELDS)
    if practice is None:
        return None
    practice["author"] = select_by_id(conn, "profiles", practice.get("author_id"), PROFILE_FIELDS)
    elements = []
    if "practice_id" in table_columns(conn, "elements"):
        rows = conn.execute("SELECT * FROM elements WHERE practice_id=? ORDER BY position,id", (practice_id,)).fetchall()
        for element_row in rows:
            element = row_dict(element_row, ELEMENT_FIELDS)
            options = []
            if "element_id" in table_columns(conn, "options"):
                for option_row in conn.execute("SELECT * FROM options WHERE element_id=? ORDER BY position,id", (element["id"],)):
                    option = row_dict(option_row, OPTION_FIELDS)
                    option["tool"] = tool_public(conn, option.get("tool_id")) if option.get("tool_id") else None
                    options.append(option)
            element["options"] = options
            elements.append(element)
    practice["elements"] = elements
    practice["mentions"] = []
    mention_cols = table_columns(conn, "practice_tool_mentions")
    if {"practice_id", "tool_id"}.issubset(mention_cols):
        for mention_row in conn.execute("SELECT * FROM practice_tool_mentions WHERE practice_id=? ORDER BY position", (practice_id,)):
            mention = row_dict(mention_row, MENTION_FIELDS) or {}
            mention["tool"] = tool_public(conn, mention.get("tool_id"))
            setup = None
            setup_cols = table_columns(conn, "practice_tool_setups")
            if {"practice_id", "tool_id"}.issubset(setup_cols):
                setup_row = conn.execute("SELECT * FROM practice_tool_setups WHERE practice_id=? AND tool_id=? LIMIT 1", (practice_id, mention.get("tool_id"))).fetchone()
                setup = row_dict(setup_row, SETUP_FIELDS)
            mention["install_command"] = setup.get("install_command") if setup else None
            mention["notes"] = setup.get("notes") if setup else None
            practice["mentions"].append(mention)
    return practice


def public_tool(conn, tool_id):
    tool = select_by_id(conn, "tools", tool_id, TOOL_FIELDS)
    if not tool:
        return None
    tool.setdefault("slug", tool.get("name", ""))
    return tool


class Handler(BaseHTTPRequestHandler):
    server_version = "OpenPractices/1"
    sys_version = ""

    def log_message(self, fmt, *args):
        # Default logging includes request paths, which may contain auth callback codes.
        return

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_POST(self): self.reject_write()
    def do_PUT(self): self.reject_write()
    def do_PATCH(self): self.reject_write()
    def do_DELETE(self): self.reject_write()
    def do_OPTIONS(self): self.send_response(405); self.send_header("Allow", "GET, HEAD"); self.end_headers()

    def reject_write(self):
        self.send_json(405, {"error": "This service is read-only."})

    def do_HEAD(self):
        self._route(head=True)

    def do_GET(self):
        self._route(head=False)

    def _route(self, head=False):
        parsed = urlsplit(self.path)
        path = unquote(parsed.path)
        try:
            from server.google_login import handle_google
            if self.command != "HEAD" and handle_google(self, path):
                return
        except ImportError:
            pass
        if path.startswith("/api/"):
            self.handle_api(path, parse_qs(parsed.query, keep_blank_values=True))
            return
        if path.startswith(("/auth/", "/rest/", "/storage/", "/functions/", "/rpc/")):
            self.send_json(404, {"error": "Not found."})
            return
        self.serve_static(path, head)

    def handle_api(self, path, query):
        if self.command not in ("GET", "HEAD"):
            self.reject_write(); return
        try:
            with database() as conn:
                if path == "/api/practices":
                    page = self.parse_int(query, "page", 1, 1, 1000000)
                    limit = self.parse_int(query, "limit", 10, 1, 100)
                    cols = table_columns(conn, "practices")
                    if "last_significant_at" not in cols:
                        self.send_json(500, {"error": "Public data is unavailable."}); return
                    rows = conn.execute("SELECT id FROM practices WHERE published_at IS NOT NULL AND datetime(published_at)<=CURRENT_TIMESTAMP ORDER BY last_significant_at DESC, published_at DESC, id DESC LIMIT ? OFFSET ?", (limit + 1, (page - 1) * limit)).fetchall()
                    practices = [practice_detail(conn, row["id"]) for row in rows[:limit]]
                    self.send_json(200, {"items": practices, "has_more": len(rows) > limit})
                    return
                if path.startswith("/api/practices/"):
                    practice_id = path.removeprefix("/api/practices/")
                    if not UUID_RE.fullmatch(practice_id):
                        self.send_json(404, {"error": "Not found."}); return
                    practice = practice_detail(conn, practice_id)
                    self.send_json(200, practice) if practice else self.send_json(404, {"error": "Not found."})
                    return
                if path == "/api/tools":
                    cols = table_columns(conn, "tools")
                    if "id" not in cols:
                        self.send_json(200, {"items": []}); return
                    rows = conn.execute("SELECT id FROM tools ORDER BY name,id").fetchall()
                    self.send_json(200, {"items": [public_tool(conn, row["id"]) for row in rows]})
                    return
                if path.startswith("/api/tools/"):
                    tool_id = path.removeprefix("/api/tools/")
                    if not UUID_RE.fullmatch(tool_id):
                        self.send_json(404, {"error": "Not found."}); return
                    tool = public_tool(conn, tool_id)
                    self.send_json(200, tool) if tool else self.send_json(404, {"error": "Not found."})
                    return
                self.send_json(404, {"error": "Not found."})
        except ValueError:
            self.send_json(400, {"error": "Invalid pagination parameters."})
        except sqlite3.Error:
            self.send_json(503, {"error": "Public data is temporarily unavailable."})

    @staticmethod
    def parse_int(query, name, default, minimum, maximum):
        value = query.get(name, [str(default)])[0]
        try:
            parsed = int(value)
        except ValueError:
            raise ValueError(name)
        if not minimum <= parsed <= maximum:
            raise ValueError(name)
        return parsed

    def serve_static(self, path, head=False):
        if path == "/":
            relative = "index.html"
        else:
            relative = path.lstrip("/")
        candidate = (DIST_DIR / relative).resolve()
        try:
            candidate.relative_to(DIST_DIR)
        except ValueError:
            self.send_error(404); return
        if not candidate.is_file():
            self.send_error(404); return
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        body = candidate.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if not head:
            self.wfile.write(body)


def main():
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "3109"))
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
