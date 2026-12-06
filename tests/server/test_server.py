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
          CREATE TABLE practices(id TEXT PRIMARY KEY, author_id TEXT, body TEXT, image_path TEXT, source_url TEXT, published_at TEXT, last_significant_at TEXT, updated_at TEXT, mention_format INTEGER, install_overrides TEXT, private_note TEXT);
          CREATE TABLE tools(id TEXT PRIMARY KEY, apm_id TEXT, repo_url TEXT, name TEXT, description TEXT, created_at TEXT, slug TEXT, website_url TEXT, install_command TEXT, updated_at TEXT, merged_into TEXT, urls TEXT, name_aliases TEXT, commands TEXT, install_commands TEXT, private_token TEXT);
          CREATE TABLE tool_revisions(id TEXT, tool_id TEXT, editor_id TEXT, action TEXT, before TEXT, after TEXT, created_at TEXT);
          CREATE TABLE practice_tool_setups(practice_id TEXT, tool_id TEXT, install_command TEXT, notes TEXT);
          CREATE TABLE practice_tool_mentions(practice_id TEXT, position INTEGER, tool_id TEXT, token TEXT);
          CREATE TABLE comments(id TEXT PRIMARY KEY, practice_id TEXT, author_id TEXT, body TEXT, created_at TEXT, updated_at TEXT);
          CREATE TABLE practice_reactions(practice_id TEXT, owner_id TEXT, created_at TEXT, PRIMARY KEY(practice_id,owner_id));
          CREATE TABLE saved_practices(practice_id TEXT, owner_id TEXT, created_at TEXT, PRIMARY KEY(practice_id,owner_id));
          INSERT INTO profiles VALUES ('11111111-1111-1111-1111-111111111111','Reader',NULL,'2026-01-01','secret@example.com');
          INSERT INTO practices VALUES ('22222222-2222-2222-2222-222222222222','11111111-1111-1111-1111-111111111111','Public practice body',NULL,NULL,'2026-01-01','2026-01-02','2026-01-02',1,'{}','private');
          INSERT INTO tools VALUES ('44444444-4444-4444-4444-444444444444',NULL,NULL,'Tool',NULL,'2026-01-01','tool',NULL,'run tool','2026-01-01',NULL,'[]','[]','[]','{}','hidden');
          INSERT INTO practice_tool_setups VALUES ('22222222-2222-2222-2222-222222222222','44444444-4444-4444-4444-444444444444','run tool','setup notes');
          INSERT INTO practice_tool_mentions VALUES ('22222222-2222-2222-2222-222222222222',0,'44444444-4444-4444-4444-444444444444','#tool');
          INSERT INTO comments VALUES ('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa','22222222-2222-2222-2222-222222222222','11111111-1111-1111-1111-111111111111','A reply','2026-01-02','2026-01-02');
        """)
        conn.execute("INSERT INTO practices VALUES (?,?,?,?,?,?,?,?,?,?,?)", ('88888888-8888-8888-8888-888888888888','11111111-1111-1111-1111-111111111111','Other public',None,None,'2026-01-01','2026-01-01','2026-01-01',0,'{}','private'))
        conn.execute("INSERT INTO practices VALUES (?,?,?,?,?,?,?,?,?,?,?)", ('66666666-6666-6666-6666-666666666666','11111111-1111-1111-1111-111111111111','Future',None,None,'2099-01-01','2099-01-01','2099-01-01',0,'{}','private'))
        conn.execute("INSERT INTO practices VALUES (?,?,?,?,?,?,?,?,?,?,?)", ('77777777-7777-7777-7777-777777777777','11111111-1111-1111-1111-111111111111','Unpublished',None,None,None,'2026-01-01','2026-01-01',0,'{}','private'))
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

    def setUp(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE profiles SET display_name='Reader' WHERE id='11111111-1111-1111-1111-111111111111'")
            conn.execute("DELETE FROM practices WHERE id NOT IN ('22222222-2222-2222-2222-222222222222','66666666-6666-6666-6666-666666666666','77777777-7777-7777-7777-777777777777','88888888-8888-8888-8888-888888888888')")
            conn.execute("DELETE FROM tool_revisions")
            conn.execute("DELETE FROM tools WHERE id <> '44444444-4444-4444-4444-444444444444'")

    def get(self, path):
        with urllib.request.urlopen(self.base + path) as response:
            return response.status, response.headers, response.read()

    def post_json(self, path, value, owner="11111111-1111-1111-1111-111111111111", marker=True):
        from server import google_login
        data = json.dumps(value).encode()
        headers = {"Content-Type": "application/json"}
        if marker:
            headers["X-Open-Practices"] = "1"
        if owner is not None:
            headers["Cookie"] = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, owner, 60)
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method="POST")
        return urllib.request.urlopen(request)

    def test_session_status_and_sign_out(self):
        from server import google_login
        from unittest.mock import patch

        with patch.dict(os.environ, GOOGLE_CLIENT_ID="client", GOOGLE_CLIENT_SECRET="secret"):
            url = self.base + "/auth/session"
            _, headers, body = self.get("/auth/session")
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertEqual(json.loads(body), {"signedIn": False, "loginAvailable": True, "displayName": None})
            token = google_login.sign(google_login.SESSION, "test-owner", 60)
            cookie = google_login.SESSION + "=" + token
            request = urllib.request.Request(url, headers={"Cookie": cookie})
            with urllib.request.urlopen(request) as response:
                self.assertEqual(json.load(response), {"signedIn": True, "loginAvailable": True, "displayName": None})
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
        self.assertNotIn("title", record)
        self.assertNotIn("elements", record)
        self.assertEqual(record["reply_count"], 1)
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

    def test_thread_replies_and_practice_actions(self):
        _, _, body = self.get("/api/practices/22222222-2222-2222-2222-222222222222/comments")
        self.assertEqual(json.loads(body)["items"][0]["body"], "A reply")
        with self.post_json("/api/practices/22222222-2222-2222-2222-222222222222/comments", {"body": "Another thought"}) as response:
            self.assertEqual(response.status, 201)
        with self.post_json("/api/practices/22222222-2222-2222-2222-222222222222/heart", {}) as response:
            self.assertTrue(json.load(response)["active"])
        with self.post_json("/api/practices/22222222-2222-2222-2222-222222222222/heart", {}) as response:
            self.assertFalse(json.load(response)["active"])
        with self.post_json("/api/practices/22222222-2222-2222-2222-222222222222/save", {}) as response:
            self.assertTrue(json.load(response)["active"])

    def test_writes_and_private_endpoints_are_rejected(self):
        request = urllib.request.Request(self.base + "/api/practices", data=b"{}", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(request)
        self.assertEqual(err.exception.code, 401)
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(self.base + "/rest/v1/practices")
        self.assertEqual(err.exception.code, 404)

    def test_owner_writes_are_authenticated_and_scoped(self):
        from server import google_login

        request = urllib.request.Request(self.base + "/api/practices", data=b'{"body":"Y"}', headers={"Content-Type": "application/json", "X-Open-Practices": "1"}, method="POST")
        with self.assertRaises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(request)
        self.assertEqual(error.exception.code, 401)

        with self.assertRaises(urllib.error.HTTPError) as error:
            self.post_json("/api/practices", {"body": "Body"}, owner="99999999-9999-9999-9999-999999999999")
        self.assertEqual(error.exception.code, 401)

        with self.assertRaises(urllib.error.HTTPError) as error:
            self.post_json("/api/practices", {"title": "Unsafe", "body": "Body", "author_id": "other"})
        self.assertEqual(error.exception.code, 400)

        with self.assertRaises(urllib.error.HTTPError) as error:
            self.post_json("/api/profile", {"displayName": "Reader New"}, marker=False)
        self.assertEqual(error.exception.code, 403)

        with self.post_json("/api/profile", {"displayName": "Reader New"}) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(json.load(response), {"displayName": "Reader New"})
        with urllib.request.urlopen(urllib.request.Request(self.base + "/auth/session", headers={
            "Cookie": google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "11111111-1111-1111-1111-111111111111", 60)
        })) as response:
            self.assertEqual(json.load(response)["displayName"], "Reader New")

        with self.post_json("/api/practices", {"body": "Body"}) as response:
            self.assertEqual(response.status, 201)
            practice_id = json.load(response)["id"]
        with sqlite3.connect(self.db_path) as conn:
            self.assertEqual(conn.execute("SELECT author_id FROM practices WHERE id=?", (practice_id,)).fetchone()[0], "11111111-1111-1111-1111-111111111111")

        with self.post_json("/api/tools", {"name": "New tool", "description": "Description", "url": "https://example.com/tool"}) as response:
            self.assertEqual(response.status, 201)
            tool_id = json.load(response)["id"]
        with sqlite3.connect(self.db_path) as conn:
            revision = conn.execute("SELECT editor_id,action,after FROM tool_revisions WHERE tool_id=?", (tool_id,)).fetchone()
        self.assertEqual(revision[0], "11111111-1111-1111-1111-111111111111")
        self.assertEqual(revision[1], "create")
        self.assertEqual(json.loads(revision[2])["website_url"], "https://example.com/tool")

    def test_owner_write_validation_and_size_limit(self):
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.post_json("/api/tools", {"name": "Tool", "description": "", "url": "javascript:alert(1)"})
        self.assertEqual(error.exception.code, 400)
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.post_json("/api/profile", {"displayName": "x" * 70000})
        self.assertEqual(error.exception.code, 413)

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
