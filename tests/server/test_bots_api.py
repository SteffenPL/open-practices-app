import importlib
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path


class BotsApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        os.environ["OPEN_PRACTICES_DB"] = str(Path(self.temp.name) / "bots.sqlite")
        import server.server as server_module
        self.module = importlib.reload(server_module)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), self.module.Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"
        from server import google_login
        self.cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "bot-owner", 3600)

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
            with urllib.request.urlopen(req) as response: return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error: return error.code, json.loads(error.read())

    def test_issue_default_token_read_and_write_tier_gate(self):
        status, bot_data = self.request("GET", "/api/bots", cookie=self.cookie)
        self.assertEqual(status, 200)
        bot = bot_data["items"][0]
        self.assertTrue(bot["isDefault"])
        status, token = self.request("POST", "/api/tokens", {"name": "readonly"}, cookie=self.cookie)
        self.assertEqual(status, 201)
        self.assertEqual(token["botId"], bot["id"])
        self.assertEqual(token["tier"], "read-only")
        self.assertEqual(datetime.fromisoformat(token["expiresAt"].replace("Z", "+00:00")) - datetime.fromisoformat(token["createdAt"].replace("Z", "+00:00")), timedelta(days=30))
        bearer = token["token"]
        from server.db import get_db
        conn = get_db()
        stored_hash = conn.execute("SELECT token_hash FROM access_tokens WHERE id = ?", (token["id"],)).fetchone()[0]
        conn.close()
        self.assertNotEqual(stored_hash, bearer)
        self.assertEqual(len(stored_hash), 64)
        status, profile = self.request("GET", "/api/profile", bearer=bearer)
        self.assertEqual(status, 200)
        self.assertTrue(profile["id"])
        status, denied = self.request("POST", "/api/practices", {"body": {"root": {"children": []}}}, bearer=bearer)
        self.assertEqual(status, 403)
        self.assertIn("read-only", denied["error"])

    def test_expiry_and_revocation_are_enforced_by_http(self):
        expiry = (datetime.now(timezone.utc) + timedelta(days=1)).date().isoformat()
        status, token = self.request("POST", "/api/tokens", {"tier": "read-write", "expiresAt": expiry}, cookie=self.cookie)
        self.assertEqual(status, 201)
        bearer = token["token"]
        self.assertEqual(self.request("GET", "/api/profile", bearer=bearer)[0], 200)
        from server.db import get_db
        conn = get_db()
        conn.execute("UPDATE access_tokens SET expires_at = ? WHERE id = ?", ((datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat().replace("+00:00", "Z"), token["id"]))
        conn.commit(); conn.close()
        self.assertEqual(self.request("GET", "/api/profile", bearer=bearer)[0], 401)

        status, token2 = self.request("POST", "/api/tokens", {"tier": "read-write"}, cookie=self.cookie)
        self.assertEqual(status, 201)
        self.assertEqual(self.request("DELETE", "/api/tokens/" + token2["id"], cookie=self.cookie)[0], 200)
        self.assertEqual(self.request("GET", "/api/profile", bearer=token2["token"])[0], 401)


if __name__ == "__main__":
    unittest.main()
