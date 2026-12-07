import importlib
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path


class ExportApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        os.environ["OPEN_PRACTICES_DB"] = str(Path(self.temp.name) / "export.sqlite")
        import server.server as server_module
        self.module = importlib.reload(server_module)
        from http.server import ThreadingHTTPServer
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), self.module.Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"
        from server import google_login
        self.cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "owner-a", 3600)

    def tearDown(self):
        self.httpd.shutdown(); self.thread.join(); self.httpd.server_close()
        self.temp.cleanup(); os.environ.pop("OPEN_PRACTICES_DB", None)

    def request(self, method, path, data=None, *, cookie=None, bearer=None):
        raw = None if data is None else json.dumps(data).encode()
        headers = {"Origin": self.base}
        if cookie: headers["Cookie"] = cookie
        if bearer: headers["Authorization"] = "Bearer " + bearer
        if raw is not None: headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=raw, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req) as response:
                return response.status, json.loads(response.read()), response.headers
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read()), error.headers

    def test_linked_export_keeps_duplicate_records_attributed_and_unlink_changes_scope(self):
        from server.db import get_db
        from server.profiles import ensure_profile
        from server.profiles import update_profile
        from server.groups import link_profiles, unlink_profile
        conn = get_db()
        first = ensure_profile(conn, "owner-a")
        second = ensure_profile(conn, "owner-b")
        outsider = ensure_profile(conn, "outsider")
        conn.execute("INSERT INTO practices(id,author_profile_id,body,published_at,updated_at) VALUES ('p1',?,'{\"root\":{\"children\":[]}}','one','one')", (first["id"],))
        conn.execute("INSERT INTO practices(id,author_profile_id,body,published_at,updated_at) VALUES ('p2',?,'{\"root\":{\"children\":[]}}','two','two')", (second["id"],))
        conn.execute("INSERT INTO practices(id,author_profile_id,body,published_at,updated_at) VALUES ('outside',?,'{}','three','three')", (outsider["id"],))
        conn.execute("INSERT INTO github_listings(id,profile_id,category,name,source_url,github_owner,github_repo) VALUES ('l1',?,'skill','same','https://github.com/acme/x','acme','x'), ('l2',?,'skill','same','https://github.com/acme/x','acme','x')", (first["id"], second["id"]))
        conn.execute("INSERT INTO practice_reactions(profile_id,target_type,target_id,reaction,created_at) VALUES (?, 'practice','outside','like','one'), (?, 'practice','outside','like','two')", (first["id"], second["id"]))
        link_profiles(conn, first["id"], second["id"])
        update_profile(conn, first["id"], {"displayName": "Chosen owner", "pictureUrl": "https://example.test/chosen.png"})
        conn.commit(); conn.close()

        status, data, headers = self.request("GET", "/api/profile/export", cookie=self.cookie)
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertEqual({item["profile_id"] for item in data["practices"]}, {first["id"], second["id"]})
        self.assertEqual([item["id"] for item in data["skills"]], ["l1", "l2"])
        self.assertEqual({item["profile_id"] for item in data["likes"]}, {first["id"], second["id"]})
        self.assertEqual(len(data["identityPreferences"]), 2)
        self.assertEqual({item["display_name"] for item in data["identityPreferences"]}, {"Chosen owner"})
        self.assertNotIn("outside", {item["id"] for item in data["practices"]})

        conn = get_db(); unlink_profile(conn, first["id"], second["id"]); conn.commit(); conn.close()
        status, data, _ = self.request("GET", "/api/profile/export", cookie=self.cookie)
        self.assertEqual(status, 200)
        self.assertEqual({item["id"] for item in data["practices"]}, {"p1"})
        self.assertEqual([item["id"] for item in data["skills"]], ["l1"])

    def test_admin_token_exports_only_original_profile_and_never_token_hash_or_subject(self):
        from server.db import get_db
        from server.profiles import ensure_profile
        from server.groups import link_profiles
        conn = get_db()
        first = ensure_profile(conn, "owner-a")
        second = ensure_profile(conn, "owner-b")
        conn.execute("INSERT INTO practices(id,author_profile_id,body,published_at,updated_at) VALUES ('a',?,'{}','one','one'), ('b',?,'{}','two','two')", (first["id"], second["id"]))
        link_profiles(conn, first["id"], second["id"])
        conn.commit(); conn.close()
        status, token_data, _ = self.request("POST", "/api/tokens", {"name": "exporter", "tier": "read-write-admin"}, cookie=self.cookie)
        self.assertEqual(status, 201)
        status, data, _ = self.request("GET", "/api/profile/export", bearer=token_data["token"])
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in data["practices"]], ["a"])
        serialized = json.dumps(data)
        self.assertNotIn(token_data["token"], serialized)
        self.assertNotIn("token_hash", serialized)
        self.assertNotIn("google_subject", serialized)
        self.assertEqual({token["name"] for token in data["tokens"]}, {"exporter"})

    def test_read_write_token_cannot_export(self):
        status, token, _ = self.request("POST", "/api/tokens", {"tier": "read-write"}, cookie=self.cookie)
        self.assertEqual(status, 201)
        status, _, _ = self.request("GET", "/api/profile/export", bearer=token["token"])
        self.assertEqual(status, 403)


if __name__ == "__main__":
    unittest.main()
