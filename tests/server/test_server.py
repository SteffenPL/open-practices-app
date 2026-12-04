import importlib
import json
import os
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer


class ReadOnlyServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.temp_dir.name) / "app.sqlite"
        cls.dist_dir = Path(cls.temp_dir.name) / "dist"
        cls.dist_dir.mkdir()
        (cls.dist_dir / "index.html").write_text("<h1>app</h1>")
        (cls.dist_dir / "main.js").write_text("ok")
        conn = sqlite3.connect(cls.db_path)
        conn.executescript("""
          CREATE TABLE profiles(id TEXT PRIMARY KEY, display_name TEXT, avatar_url TEXT, created_at TEXT, private_email TEXT);
          CREATE TABLE practices(id TEXT PRIMARY KEY, author_id TEXT, title TEXT, body TEXT, image_path TEXT, source_url TEXT, published_at TEXT, last_significant_at TEXT, updated_at TEXT, mention_format INTEGER, install_overrides TEXT, private_note TEXT);
          CREATE TABLE elements(id TEXT PRIMARY KEY, practice_id TEXT, position INTEGER, name TEXT, description TEXT, require_options TEXT, reject_options TEXT);
          CREATE TABLE options(id TEXT PRIMARY KEY, element_id TEXT, position INTEGER, name TEXT, description TEXT, tool_id TEXT);
          CREATE TABLE tools(id TEXT PRIMARY KEY, name TEXT, slug TEXT, install_command TEXT, merged_into TEXT, private_token TEXT);
          CREATE TABLE practice_tool_setups(practice_id TEXT, tool_id TEXT, install_command TEXT, notes TEXT);
          CREATE TABLE practice_tool_mentions(practice_id TEXT, position INTEGER, tool_id TEXT, token TEXT);
          INSERT INTO profiles VALUES ('11111111-1111-1111-1111-111111111111','Reader',NULL,'2026-01-01','secret@example.com');
          INSERT INTO practices VALUES ('22222222-2222-2222-2222-222222222222','11111111-1111-1111-1111-111111111111','Public practice','body',NULL,NULL,'2026-01-01','2026-01-02','2026-01-02',1,'{}','private');
          INSERT INTO elements VALUES ('33333333-3333-3333-3333-333333333333','22222222-2222-2222-2222-222222222222',0,'Step',NULL,'[]','[]');
          INSERT INTO tools VALUES ('44444444-4444-4444-4444-444444444444','Tool','tool','run tool',NULL,'hidden');
          INSERT INTO options VALUES ('55555555-5555-5555-5555-555555555555','33333333-3333-3333-3333-333333333333',0,'Use tool',NULL,'44444444-4444-4444-4444-444444444444');
          INSERT INTO practice_tool_setups VALUES ('22222222-2222-2222-2222-222222222222','44444444-4444-4444-4444-444444444444','run tool','setup notes');
          INSERT INTO practice_tool_mentions VALUES ('22222222-2222-2222-2222-222222222222',0,'44444444-4444-4444-4444-444444444444','#tool');
        """)
        conn.execute("INSERT INTO practices VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", ('88888888-8888-8888-8888-888888888888','11111111-1111-1111-1111-111111111111','Other public','body',None,None,'2026-01-01','2026-01-01','2026-01-01',0,'{}','private'))
        conn.execute("INSERT INTO practices VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", ('66666666-6666-6666-6666-666666666666','11111111-1111-1111-1111-111111111111','Future','body',None,None,'2099-01-01','2099-01-01','2099-01-01',0,'{}','private'))
        conn.execute("INSERT INTO practices VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", ('77777777-7777-7777-7777-777777777777','11111111-1111-1111-1111-111111111111','Unpublished','body',None,None,None,'2026-01-01','2026-01-01',0,'{}','private'))
        conn.commit(); conn.close()
        os.environ["SQLITE_DB_PATH"] = str(cls.db_path)
        os.environ["APP_DIST_DIR"] = str(cls.dist_dir)
        import server.server as module
        cls.module = importlib.reload(module)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), cls.module.Handler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown(); cls.thread.join(); cls.httpd.server_close()
        cls.temp_dir.cleanup()
        os.environ.pop("SQLITE_DB_PATH", None); os.environ.pop("APP_DIST_DIR", None)

    def get(self, path):
        with urllib.request.urlopen(self.base + path) as response:
            return response.status, response.headers, response.read()

    def test_session_status_and_sign_out(self):
        from server import google_login
        from unittest.mock import patch

        with patch.dict(os.environ, GOOGLE_CLIENT_ID="client", GOOGLE_CLIENT_SECRET="secret"):
            url = self.base + "/auth/session"
            _, headers, body = self.get("/auth/session")
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertEqual(json.loads(body), {"signedIn": False, "loginAvailable": True})
            token = google_login.sign(google_login.SESSION, "test-owner", 60)
            cookie = google_login.SESSION + "=" + token
            request = urllib.request.Request(url, headers={"Cookie": cookie})
            with urllib.request.urlopen(request) as response:
                self.assertEqual(json.load(response), {"signedIn": True, "loginAvailable": True})
            request = urllib.request.Request(self.base + "/auth/logout", method="POST")
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(request)
            self.assertEqual(error.exception.code, 403)
            import http.client
            client = http.client.HTTPConnection("127.0.0.1", self.httpd.server_port)
            try:
                client.request("POST", "/auth/logout", headers={
                    "Origin": "null", "Sec-Fetch-Site": "same-origin", "Cookie": cookie,
                })
                response = client.getresponse()
                self.assertEqual(response.status, 303)
                self.assertEqual(response.getheader("Location"), "/")
                self.assertIn(google_login.cookie(google_login.SESSION, "", 0),
                              response.msg.get_all("Set-Cookie"))
            finally:
                client.close()

    def test_projected_public_practice_and_dependencies(self):
        status, _, body = self.get("/api/practices/22222222-2222-2222-2222-222222222222")
        record = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(record["mention_format"], True)
        self.assertIs(record["mention_format"], True)
        self.assertEqual(record["author"]["display_name"], "Reader")
        self.assertNotIn("private_email", record["author"])
        self.assertNotIn("private_note", record)
        self.assertEqual(record["elements"][0]["options"][0]["tool"]["name"], "Tool")
        self.assertEqual(record["mentions"][0]["notes"], "setup notes")
        self.assertNotIn("private_token", record["mentions"][0]["tool"])

    def test_list_and_tool_routes(self):
        _, _, body = self.get("/api/practices?page=1&limit=1")
        result = json.loads(body)
        self.assertEqual(len(result["items"]), 1)
        self.assertTrue(result["has_more"])
        _, _, body = self.get("/api/practices/88888888-8888-8888-8888-888888888888")
        self.assertIs(json.loads(body)["mention_format"], False)
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(self.base + "/api/practices/66666666-6666-6666-6666-666666666666")
        self.assertEqual(err.exception.code, 404)
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(self.base + "/api/practices/77777777-7777-7777-7777-777777777777")
        self.assertEqual(err.exception.code, 404)
        _, _, body = self.get("/api/tools")
        self.assertEqual(json.loads(body)["items"][0]["name"], "Tool")

    def test_writes_and_private_endpoints_are_rejected(self):
        request = urllib.request.Request(self.base + "/api/practices", data=b"{}", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(request)
        self.assertEqual(err.exception.code, 405)
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(self.base + "/rest/v1/practices")
        self.assertEqual(err.exception.code, 404)

    def test_static_spa_assets_and_traversal(self):
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(self.base + "/practice/some-id")
        self.assertEqual(err.exception.code, 404)
        self.assertEqual(self.get("/main.js")[0], 200)
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(self.base + "/%2e%2e/app.sqlite")

    def test_head_returns_no_body(self):
        request = urllib.request.Request(self.base + "/main.js", method="HEAD")
        with urllib.request.urlopen(request) as response:
            self.assertEqual(response.read(), b"")
            self.assertEqual(response.headers["Content-Length"], "2")


if __name__ == "__main__":
    unittest.main()
