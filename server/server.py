"""HTTP server for public Open Practices reads and verified owner updates.

Public data is explicitly projected from SQLite. Owner writes require a signed
session and same-origin JSON marker, then commit atomically.
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from server.google_login import handle_google, session_owner, sign_out

ROOT = Path(__file__).resolve().parents[1]
DIST_DIR = Path(os.environ.get("APP_DIST_DIR", ROOT / "dist")).resolve()
DB_PATH = Path(os.environ.get("SQLITE_DB_PATH", ROOT / "data" / "app.sqlite")).resolve()
UUID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")

# These are the only columns allowed to cross the public API boundary.
PRACTICE_FIELDS = ("id", "author_id", "body", "image_path", "source_url",
                   "published_at", "last_significant_at", "updated_at", "mention_format", "install_overrides")
PROFILE_FIELDS = ("id", "display_name", "avatar_url")
TOOL_FIELDS = ("id", "apm_id", "repo_url", "name", "description", "slug", "website_url", "install_command",
               "install_commands", "updated_at", "merged_into", "urls", "name_aliases", "commands")
MENTION_FIELDS = ("practice_id", "position", "tool_id", "token")
SETUP_FIELDS = ("practice_id", "tool_id", "install_command", "notes")
JSON_FIELDS = {"require_options", "reject_options", "install_overrides", "install_commands", "urls", "name_aliases", "commands"}


def db_connect() -> sqlite3.Connection:
    # URI mode=ro and query_only provide defense in depth if future routes
    # accidentally attempt a mutation. Raw migration snapshots are not served.
    conn = sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON")
    return conn

@contextmanager
def database():
    conn = db_connect()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def writable_database():
    conn = sqlite3.connect(DB_PATH, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def reject_json_constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")


def as_json_bool(value):
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return bool(value)


def timestamp_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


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


def projected_query(conn, table: str, fields: tuple[str, ...], where: str, params: tuple):
    columns = ",".join(f'"{name}"' for name in fields)
    return conn.execute(f'SELECT {columns} FROM "{table}" WHERE {where}', params).fetchone()


def select_by_id(conn, table, id_value, allowed):
    row = projected_query(conn, table, allowed, "id=?", (id_value,))
    return row_dict(row, allowed)


def tool_public(conn, tool_id):
    return select_by_id(conn, "tools", tool_id, TOOL_FIELDS)


def practice_detail(conn, practice_id):
    fields = ",".join(f'"{name}"' for name in PRACTICE_FIELDS)
    row = conn.execute(f"SELECT {fields} FROM practices WHERE id=? AND published_at IS NOT NULL AND datetime(published_at)<=CURRENT_TIMESTAMP LIMIT 1", (practice_id,)).fetchone()
    practice = row_dict(row, PRACTICE_FIELDS)
    if practice is None:
        return None
    if practice.get("mention_format") is not None:
        practice["mention_format"] = as_json_bool(practice["mention_format"])
    practice["author"] = select_by_id(conn, "profiles", practice.get("author_id"), PROFILE_FIELDS)
    image_path = practice.get("image_path")
    practice["image_url"] = image_path if isinstance(image_path, str) and image_path.startswith(("https://", "http://")) else None
    practice["reply_count"] = conn.execute("SELECT COUNT(*) FROM comments WHERE practice_id=?", (practice_id,)).fetchone()[0]
    practice["mentions"] = []
    mention_fields = ",".join(f'"{name}"' for name in MENTION_FIELDS)
    for mention_row in conn.execute(f"SELECT {mention_fields} FROM practice_tool_mentions WHERE practice_id=? ORDER BY CAST(position AS INTEGER)", (practice_id,)):
        mention = row_dict(mention_row, MENTION_FIELDS) or {}
        mention["tool"] = tool_public(conn, mention.get("tool_id"))
        setup_row = conn.execute("SELECT install_command,notes FROM practice_tool_setups WHERE practice_id=? AND tool_id=? LIMIT 1", (practice_id, mention.get("tool_id"))).fetchone()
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

    def do_POST(self):
        if self.path == "/auth/logout":
            sign_out(self)
            return
        parsed = urlsplit(self.path)
        path = unquote(parsed.path)
        if path.startswith("/api/"):
            self.handle_api(path, parse_qs(parsed.query, keep_blank_values=True))
        else:
            self.reject_write()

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
        if not head and handle_google(self, path):
            return
        if path.startswith("/api/"):
            self.handle_api(path, parse_qs(parsed.query, keep_blank_values=True))
            return
        if path.startswith(("/auth/", "/rest/", "/storage/", "/functions/", "/rpc/")):
            self.send_json(404, {"error": "Not found."})
            return
        self.serve_static(path, head)

    def handle_api(self, path, query):
        if self.command == "POST":
            if path in {"/api/profile", "/api/practices", "/api/tools"} or re.fullmatch(r"/api/practices/[0-9a-fA-F-]{36}/(comments|heart|save)", path):
                self.handle_owner_write(path)
            else:
                self.reject_write()
            return
        if self.command not in ("GET", "HEAD"):
            self.reject_write(); return
        try:
            with database() as conn:
                if path == "/api/practices":
                    page = self.parse_int(query, "page", 1, 1, 1000000)
                    limit = self.parse_int(query, "limit", 10, 1, 100)
                    rows = conn.execute("SELECT id FROM practices WHERE published_at IS NOT NULL AND datetime(published_at)<=CURRENT_TIMESTAMP ORDER BY last_significant_at DESC, published_at DESC, id DESC LIMIT ? OFFSET ?", (limit + 1, (page - 1) * limit)).fetchall()
                    practices = [practice_detail(conn, row["id"]) for row in rows[:limit]]
                    self.send_json(200, {"items": practices, "has_more": len(rows) > limit})
                    return
                match = re.fullmatch(r"/api/practices/([0-9a-fA-F-]{36})/comments", path)
                if match:
                    published = conn.execute("SELECT 1 FROM practices WHERE id=? AND published_at IS NOT NULL AND datetime(published_at)<=CURRENT_TIMESTAMP", (match.group(1),)).fetchone()
                    if not published:
                        self.send_json(404, {"error": "Not found."}); return
                    rows = conn.execute("SELECT c.id,c.practice_id,c.author_id,c.body,c.created_at,p.display_name FROM comments c LEFT JOIN profiles p ON p.id=c.author_id WHERE c.practice_id=? ORDER BY c.created_at,c.id", (match.group(1),)).fetchall()
                    self.send_json(200, {"items": [dict(row) for row in rows]})
                    return
                if path.startswith("/api/practices/"):
                    practice_id = path.removeprefix("/api/practices/")
                    if not UUID_RE.fullmatch(practice_id):
                        self.send_json(404, {"error": "Not found."}); return
                    practice = practice_detail(conn, practice_id)
                    self.send_json(200, practice) if practice else self.send_json(404, {"error": "Not found."})
                    return
                if path == "/api/tools":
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


    def handle_owner_write(self, path):
        owner = session_owner(self)
        if not owner:
            self.send_json(401, {"error": "Sign in to make this change."})
            return
        if self.headers.get("X-Open-Practices") != "1":
            self.send_json(403, {"error": "A same-origin request marker is required."})
            return
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            self.send_json(415, {"error": "Send a JSON request body."})
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self.send_json(400, {"error": "Invalid request length."})
            return
        if length < 1:
            self.send_json(400, {"error": "A JSON request body is required."})
            return
        if length > 65536:
            self.send_json(413, {"error": "Request body is too large."})
            return
        try:
            payload = json.loads(self.rfile.read(length), parse_constant=reject_json_constant)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
            self.send_json(400, {"error": "Invalid JSON request body."})
            return
        if not isinstance(payload, dict):
            self.send_json(400, {"error": "The request body must be an object."})
            return
        try:
            with writable_database() as conn:
                if conn.execute("SELECT 1 FROM profiles WHERE id=?", (owner,)).fetchone() is None:
                    raise PermissionError
                interaction = re.fullmatch(r"/api/practices/([0-9a-fA-F-]{36})/(comments|heart|save)", path)
                if interaction:
                    result = (201, self.practice_interaction(conn, owner, interaction.group(1), interaction.group(2), payload))
                elif path == "/api/profile":
                    result = (200, self.create_or_update_profile(conn, owner, payload))
                elif path == "/api/practices":
                    result = (201, self.create_practice(conn, owner, payload))
                else:
                    result = (201, self.create_tool(conn, owner, payload))
            self.send_json(*result)
        except PermissionError:
            self.send_json(401, {"error": "The signed-in owner is not recognized."})
        except ValueError as error:
            self.send_json(400, {"error": str(error)})
        except sqlite3.IntegrityError:
            self.send_json(409, {"error": "This change conflicts with existing data."})
        except sqlite3.Error:
            self.send_json(503, {"error": "The change could not be saved."})

    def create_or_update_profile(self, conn, owner, payload):
        if set(payload) != {"displayName"}:
            raise ValueError("Provide only displayName.")
        display_name = payload["displayName"]
        if not isinstance(display_name, str):
            raise ValueError("displayName must be text.")
        display_name = display_name.strip()
        if not 1 <= len(display_name) <= 80:
            raise ValueError("displayName must contain 1 to 80 characters.")
        cursor = conn.execute("UPDATE profiles SET display_name=? WHERE id=?", (display_name, owner))
        if cursor.rowcount != 1:
            raise ValueError("The signed-in owner profile was not found.")
        return {"displayName": display_name}

    def create_practice(self, conn, owner, payload):
        if set(payload) != {"body"}:
            raise ValueError("Provide only body.")
        body = payload["body"]
        if not isinstance(body, str) or len(body) > 50000:
            raise ValueError("body must be text up to 50000 characters.")
        body = body.strip()
        if not body:
            raise ValueError("body must contain text.")
        now = timestamp_now()
        practice_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO practices (id,author_id,body,image_path,source_url,published_at,last_significant_at,updated_at,mention_format,install_overrides) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (practice_id, owner, body, None, None, now, now, now, 0, "{}"),
        )
        return {"id": practice_id}

    def practice_interaction(self, conn, owner, practice_id, kind, payload):
        if conn.execute("SELECT 1 FROM practices WHERE id=? AND published_at IS NOT NULL", (practice_id,)).fetchone() is None:
            raise ValueError("Practice not found.")
        table = "practice_reactions" if kind == "heart" else "saved_practices"
        if kind in {"heart", "save"}:
            if payload:
                raise ValueError("This action does not accept fields.")
            row = conn.execute(f"SELECT 1 FROM {table} WHERE practice_id=? AND owner_id=?", (practice_id, owner)).fetchone()
            if row:
                conn.execute(f"DELETE FROM {table} WHERE practice_id=? AND owner_id=?", (practice_id, owner))
                active = False
            else:
                now = timestamp_now()
                conn.execute(f"INSERT INTO {table}(practice_id,owner_id,created_at) VALUES(?,?,?)", (practice_id, owner, now))
                active = True
            return {"active": active}
        if kind == "comments":
            body = payload.get("body") if set(payload) == {"body"} else None
            if not isinstance(body, str) or not body.strip() or len(body) > 10000:
                raise ValueError("Write a reply up to 10000 characters.")
            comment_id = str(uuid.uuid4())
            now = timestamp_now()
            conn.execute("INSERT INTO comments(id,practice_id,author_id,body,created_at,updated_at) VALUES(?,?,?,?,?,?)", (comment_id, practice_id, owner, body.strip(), now, now))
            return {"id": comment_id}
        raise ValueError("Unsupported action.")

    def create_tool(self, conn, owner, payload):
        if set(payload) != {"name", "description", "url"}:
            raise ValueError("Provide only name, description, and url.")
        name, description, url = payload["name"], payload["description"], payload["url"]
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 120:
            raise ValueError("name must contain 1 to 120 characters.")
        if not isinstance(description, str) or len(description) > 12000:
            raise ValueError("description must be text up to 12000 characters.")
        if not isinstance(url, str) or len(url) > 2048 or any(ch.isspace() or ord(ch) < 32 for ch in url):
            raise ValueError("url must be a valid HTTP or HTTPS URL.")
        parsed = urlsplit(url)
        try:
            has_host = bool(parsed.hostname)
            _ = parsed.port
        except ValueError:
            has_host = False
        if parsed.scheme.lower() not in {"http", "https"} or not has_host or parsed.username or parsed.password:
            raise ValueError("url must be a valid HTTP or HTTPS URL.")
        tool_id = str(uuid.uuid4())
        slug_part = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-") or "tool"
        slug = f"{slug_part[:140]}-{tool_id[:8]}"
        now = timestamp_now()
        fields = {
            "id": tool_id, "apm_id": None, "repo_url": None, "name": name.strip(),
            "description": description.strip() or None, "created_at": now, "slug": slug,
            "website_url": url, "install_command": None, "updated_at": now,
            "merged_into": None, "urls": [url], "name_aliases": [], "commands": [],
            "install_commands": {},
        }
        columns = ",".join(f'"{key}"' for key in fields)
        placeholders = ",".join("?" for _ in fields)
        conn.execute(f"INSERT INTO tools ({columns}) VALUES ({placeholders})", tuple(
            json.dumps(value, separators=(",", ":")) if isinstance(value, (list, dict)) else value
            for value in fields.values()
        ))
        revision_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO tool_revisions (id,tool_id,editor_id,action,before,after,created_at) VALUES (?,?,?,?,?,?,?)",
            (revision_id, tool_id, owner, "create", None, json.dumps(fields, separators=(",", ":")), now),
        )
        return {"id": tool_id}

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
