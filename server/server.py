"""Minimal HTTP shell for the Open Practices rebuild."""
from __future__ import annotations

import json
import mimetypes
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from server.google_login import handle_google, sign_out
from server.api import handle_api

ROOT = Path(__file__).resolve().parents[1]
DIST_DIR = Path(os.environ.get("APP_DIST_DIR", ROOT / "dist")).resolve()


class Handler(BaseHTTPRequestHandler):
    server_version = "OpenPractices/1"
    sys_version = ""

    def send_response(self, code, message=None):
        super().send_response(code, message)
        if code < 200 or code >= 300 or self.command not in ("POST", "PATCH", "DELETE"):
            return
        path = urlsplit(self.path).path
        practice_id = r"[0-9a-fA-F-]{36}"
        contribution_write = (
            (path == "/api/practices" and self.command == "POST")
            or (path == "/api/artifacts" and self.command == "POST")
            or bool(re.fullmatch(rf"/api/practices/{practice_id}", path) and self.command in ("PATCH", "DELETE"))
            or bool(re.fullmatch(rf"/api/practices/{practice_id}/replies", path) and self.command == "POST")
            or bool(re.fullmatch(rf"/api/practices/{practice_id}/replies/{practice_id}", path) and self.command in ("PATCH", "DELETE"))
            or bool(re.fullmatch(rf"/api/artifacts/{practice_id}", path) and self.command in ("PATCH", "DELETE"))
            or bool(re.fullmatch(rf"/api/artifacts/{practice_id}/comments", path) and self.command == "POST")
            or bool(re.fullmatch(rf"/api/artifacts/{practice_id}/comments/{practice_id}", path) and self.command in ("PATCH", "DELETE"))
        )
        if contribution_write:
            from server.search import schedule_embedding_refresh
            schedule_embedding_refresh()

    def log_message(self, fmt, *args):
        # Request URLs can contain OAuth codes and state values.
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
        parsed = urlsplit(self.path)
        if parsed.path == "/auth/logout":
            sign_out(self)
        elif handle_api(self, unquote(parsed.path), parsed.query):
            return
        else:
            self.send_json(404, {"error": "Not found."})

    def do_PUT(self): self._route_api_write()
    def do_PATCH(self): self._route_api_write()
    def do_DELETE(self): self._route_api_write()

    def _route_api_write(self):
        parsed = urlsplit(self.path)
        if handle_api(self, unquote(parsed.path), parsed.query):
            return
        self.reject_write()
    def do_OPTIONS(self):
        self.send_response(405)
        self.send_header("Allow", "GET, HEAD")
        self.end_headers()

    def reject_write(self):
        self.send_json(405, {"error": "This service does not accept writes."})

    def do_HEAD(self):
        self._route(head=True)

    def do_GET(self):
        self._route()

    def _route(self, head=False):
        parsed = urlsplit(self.path)
        path = unquote(parsed.path)
        if not head and handle_google(self, path):
            return
        if path.startswith(("/u/", "/artifacts/", "/practices/")):
            from server.db import get_db
            from server.public_artifacts import handle_route as handle_public_artifact
            conn = get_db()
            try:
                if handle_public_artifact(self, conn, path, parsed.query):
                    return
            finally:
                conn.close()
        if handle_api(self, path, parsed.query):
            return
        if path.startswith(("/api/", "/auth/", "/rest/", "/storage/", "/functions/", "/rpc/")):
            self.send_json(404, {"error": "Not found."})
            return
        self.serve_static(path, head)

    def serve_static(self, path, head=False):
        # Only files inside the configured build directory can be returned.
        # Do not turn unknown application URLs into an index.html fallback.
        relative = "index.html" if path == "/" else path.lstrip("/")
        if "\\" in relative or "\x00" in relative:
            self.send_error(404)
            return
        candidate = (DIST_DIR / relative).resolve()
        try:
            candidate.relative_to(DIST_DIR)
        except ValueError:
            self.send_error(404)
            return
        if not candidate.is_file():
            self.send_error(404)
            return
        body = candidate.read_bytes()
        self.send_response(200)
        content_type = "text/plain; charset=utf-8" if candidate.suffix in {".sh", ".ps1"} else mimetypes.guess_type(candidate.name)[0]
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if not head:
            self.wfile.write(body)


def main():
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "3109"))
    from server.search import schedule_embedding_refresh
    schedule_embedding_refresh()
    from server.git_sources import schedule_refresh as schedule_git_source_refresh
    schedule_git_source_refresh()
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
