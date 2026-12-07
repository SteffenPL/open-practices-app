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

    def test_admin_token_manages_only_its_original_profile_with_bounded_delegation(self):
        _, first_bot = self.request("GET", "/api/bots", cookie=self.cookie)
        default_bot = first_bot["items"][0]
        _, second_bot = self.request("POST", "/api/bots", {"name": "Sibling"}, cookie=self.cookie)
        _, non_default_issuer = self.request("POST", "/api/tokens", {
            "name": "non-default issuer", "tier": "read-write-admin", "botId": second_bot["id"],
        }, cookie=self.cookie)
        _, delegated_from_non_default = self.request("POST", "/api/tokens", {
            "name": "default scoped child", "tier": "read-only",
        }, bearer=non_default_issuer["token"])
        self.assertEqual(delegated_from_non_default["botId"], default_bot["id"])
        _, root = self.request("POST", "/api/tokens", {
            "name": "root admin", "tier": "read-write-admin", "botId": default_bot["id"],
            "expiresAt": (datetime.now(timezone.utc) + timedelta(days=20)).date().isoformat(),
        }, cookie=self.cookie)
        _, independent = self.request("POST", "/api/tokens", {"name": "independent", "tier": "read-only"}, cookie=self.cookie)

        self.assertEqual(self.request("PATCH", "/api/profile", {"displayName": "Bot edit"}, bearer=root["token"])[0], 200)
        self.assertEqual(self.request("PATCH", "/api/bots/" + second_bot["id"], {"name": "Admin edit"}, bearer=root["token"])[0], 200)
        self.assertEqual(self.request("GET", "/api/tokens", bearer=root["token"])[0], 200)

        _, child = self.request("POST", "/api/tokens", {
            "name": "delegated admin", "tier": "read-write-admin", "expiresAt":
                (datetime.now(timezone.utc) + timedelta(days=40)).date().isoformat(),
        }, bearer=root["token"])
        self.assertEqual(child["botId"], default_bot["id"])
        self.assertLessEqual(datetime.fromisoformat(child["expiresAt"].replace("Z", "+00:00")),
                             datetime.fromisoformat(root["expiresAt"].replace("Z", "+00:00")))
        _, grandchild = self.request("POST", "/api/tokens", {
            "name": "delegated reader", "tier": "read-only",
            "expiresAt": (datetime.now(timezone.utc) + timedelta(days=50)).date().isoformat(),
        }, bearer=child["token"])
        self.assertLessEqual(datetime.fromisoformat(grandchild["expiresAt"].replace("Z", "+00:00")),
                             datetime.fromisoformat(child["expiresAt"].replace("Z", "+00:00")))

        # An invalid bearer never falls back to the accompanying human cookie.
        self.assertEqual(self.request("GET", "/api/bots", cookie=self.cookie, bearer="invalid")[0], 401)
        self.assertEqual(self.request("PATCH", "/api/profile", {"displayName": "Should not save"},
                                       cookie=self.cookie, bearer="invalid")[0], 401)

        self.assertEqual(self.request("DELETE", "/api/tokens/" + root["id"], bearer=root["token"])[0], 200)
        self.assertEqual(self.request("GET", "/api/profile", bearer=child["token"])[0], 401)
        self.assertEqual(self.request("GET", "/api/profile", bearer=grandchild["token"])[0], 401)
        self.assertEqual(self.request("GET", "/api/profile", bearer=independent["token"])[0], 200)

    def test_tiers_are_cumulative_and_write_token_can_edit_only_its_bot_identity(self):
        _, bots = self.request("GET", "/api/bots", cookie=self.cookie)
        bot = bots["items"][0]
        _, sibling = self.request("POST", "/api/bots", {"name": "Sibling"}, cookie=self.cookie)
        _, read_write = self.request("POST", "/api/tokens", {"tier": "read-write", "botId": bot["id"]}, cookie=self.cookie)

        self.assertEqual(self.request("GET", "/api/profile", bearer=read_write["token"])[0], 200)
        self.assertEqual(self.request("PATCH", "/api/bots/" + bot["id"], {"name": "Own bot"}, bearer=read_write["token"])[0], 200)
        self.assertEqual(self.request("PATCH", "/api/bots/" + sibling["id"], {"name": "Sibling edit"}, bearer=read_write["token"])[0], 403)
        self.assertEqual(self.request("PATCH", "/api/profile", {"displayName": "No"}, bearer=read_write["token"])[0], 403)
        self.assertEqual(self.request("GET", "/api/tokens", bearer=read_write["token"])[0], 403)

    def test_human_settings_span_linked_profiles_but_admin_tokens_stay_original(self):
        try:
            import server.groups
        except ImportError:
            self.skipTest("Linked profile support is not integrated yet.")
        from server import google_login
        self.request("GET", "/api/bots", cookie=self.cookie)
        other_cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "second-bot-owner", 3600)
        self.request("GET", "/api/bots", cookie=other_cookie)
        _, other_bot = self.request("GET", "/api/bots", cookie=other_cookie)
        _, other_token = self.request("POST", "/api/tokens", {"tier": "read-write-admin"}, cookie=other_cookie)

        from server.db import get_db
        conn = get_db()
        primary_id = conn.execute("SELECT id FROM profiles WHERE google_subject=?", ("bot-owner",)).fetchone()[0]
        other_id = conn.execute("SELECT id FROM profiles WHERE google_subject=?", ("second-bot-owner",)).fetchone()[0]
        conn.execute("INSERT INTO profile_group_members(profile_id, primary_profile_id) VALUES (?, ?)", (primary_id, primary_id))
        conn.execute("INSERT INTO profile_group_members(profile_id, primary_profile_id) VALUES (?, ?)", (other_id, primary_id))
        conn.commit(); conn.close()

        _, bots = self.request("GET", "/api/bots", cookie=self.cookie)
        self.assertIn(other_bot["items"][0]["id"], [bot["id"] for bot in bots["items"]])
        _, tokens = self.request("GET", "/api/tokens", cookie=self.cookie)
        self.assertIn(other_token["id"], [token["id"] for token in tokens["items"]])

        _, delegated = self.request("POST", "/api/tokens", {
            "tier": "read-write", "botId": other_bot["items"][0]["id"],
        }, cookie=self.cookie)
        self.assertEqual(delegated["ownerProfileId"], other_id)
        _, admin_bots = self.request("GET", "/api/bots", bearer=other_token["token"])
        self.assertEqual([bot["ownerProfileId"] for bot in admin_bots["items"]], [other_id])
        self.assertEqual(self.request("PATCH", "/api/bots/" + bots["items"][0]["id"],
                                      {"name": "Cross profile"}, bearer=other_token["token"])[0], 404)


if __name__ == "__main__":
    unittest.main()
