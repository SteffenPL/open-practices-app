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

    def test_migration_preserves_existing_token_and_assigns_original_read_scope(self):
        from server.bots import issue_token, resolve_token
        from server.db import get_db, initialize_schema
        from server.profiles import ensure_profile
        conn = get_db()
        with conn:
            owner = ensure_profile(conn, "legacy-owner")
            _, secret = issue_token(conn, owner["id"], {})
            for field in ("user_scope", "content_scope"):
                conn.execute(f"ALTER TABLE access_tokens DROP COLUMN {field}")
            initialize_schema(conn)
            existing = resolve_token(conn, secret)
            self.assertEqual((existing["user_scope"], existing["content_scope"]), ("all", "all"))
            current, _ = issue_token(conn, owner["id"], {})
            self.assertEqual((current["userScope"], current["contentScope"]), ("trusted", "trusted_and_used"))
        conn.close()

    def test_owner_named_default_and_one_time_upgrade(self):
        from server.db import get_db, initialize_schema
        from server.bots import ensure_default_bot
        from server.profiles import ensure_profile

        with get_db() as conn:
            joi = ensure_profile(conn, "joi", display_name="Joi")
            bot = ensure_default_bot(conn, joi["id"])
            self.assertEqual(bot["name"], "Joi's bot")
            other = ensure_profile(conn, "custom", display_name="Sam")
            custom = ensure_default_bot(conn, other["id"])
            conn.execute("UPDATE bots SET name='Default bot' WHERE id=?", (bot["id"],))
            conn.execute("UPDATE bots SET name='Writing partner' WHERE id=?", (custom["id"],))
            conn.execute("PRAGMA user_version=0")
            initialize_schema(conn)
            self.assertEqual(ensure_default_bot(conn, joi["id"])["name"], "Joi's bot")
            self.assertEqual(ensure_default_bot(conn, other["id"])["name"], "Writing partner")
            conn.execute("UPDATE bots SET name='Default bot' WHERE id=?", (bot["id"],))
            initialize_schema(conn)
            self.assertEqual(ensure_default_bot(conn, joi["id"])["name"], "Default bot")
        conn.close()

    def test_issue_default_token_read_and_write_tier_gate(self):
        status, bot_data = self.request("GET", "/api/bots", cookie=self.cookie)
        self.assertEqual(status, 200)
        bot = bot_data["items"][0]
        self.assertTrue(bot["isDefault"])
        status, token = self.request("POST", "/api/tokens", {"name": "readonly"}, cookie=self.cookie)
        self.assertEqual(status, 201)
        self.assertEqual(token["userScope"], "trusted")
        self.assertEqual(token["contentScope"], "trusted_and_used")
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
        self.assertEqual(self.request("GET", "/api/me", bearer=bearer), (200, profile))
        self.assertEqual(self.request("GET", "/api/me")[0], 401)
        self.assertEqual(self.request("GET", "/api/me", cookie=self.cookie, bearer="invalid")[0], 401)
        self.assertEqual(self.request("PATCH", "/api/me", {}, cookie=self.cookie)[0], 405)
        status, denied = self.request("POST", "/api/practices", {"body": {"root": {"children": []}}}, bearer=bearer)
        self.assertEqual(status, 403)
        self.assertIn("read-only", denied["error"])

    def test_private_trust_and_token_scopes_intersect_and_delegate_without_widening(self):
        from server.db import get_db
        from server.profiles import ensure_profile
        conn = get_db()
        trusted = ensure_profile(conn, "trusted-person", display_name="Trusted Person")
        untrusted = ensure_profile(conn, "untrusted-person", display_name="Untrusted Person")
        conn.commit()
        conn.close()

        status, empty = self.request("GET", "/api/profile/trusted-users", cookie=self.cookie)
        self.assertEqual(status, 200)
        self.assertEqual(empty["items"], [])
        status, trust_result = self.request(
            "POST", f"/api/profile/trusted-users/{trusted['id']}", cookie=self.cookie
        )
        self.assertEqual(status, 200)
        self.assertEqual(trust_result["items"][0]["profileId"], trusted["id"])
        status, own_token = self.request("POST", "/api/tokens", {"tier": "read-only", "userScope": "own"}, cookie=self.cookie)
        self.assertEqual(status, 201)
        self.assertEqual(self.request("GET", f"/api/profile/{trusted['id']}", bearer=own_token["token"])[0], 404)

        status, trusted_token = self.request("POST", "/api/tokens", {
            "tier": "read-write-admin", "userScope": "trusted", "contentScope": "trusted",
        }, cookie=self.cookie)
        self.assertEqual(status, 201)
        self.assertEqual(self.request("GET", f"/api/profile/{trusted['id']}", bearer=trusted_token["token"])[0], 200)
        self.assertEqual(self.request("GET", f"/api/profile/{untrusted['id']}", bearer=trusted_token["token"])[0], 404)

        status, child = self.request("POST", "/api/tokens", {
            "tier": "read-only", "name": "narrow child",
        }, bearer=trusted_token["token"])
        self.assertEqual(status, 201)
        self.assertEqual(child["userScope"], "trusted")
        self.assertEqual(child["contentScope"], "trusted")
        status, own_admin = self.request("POST", "/api/tokens", {
            "tier": "read-write-admin", "userScope": "own", "contentScope": "all",
        }, cookie=self.cookie)
        self.assertEqual(status, 201)
        status, own_child = self.request("POST", "/api/tokens", {}, bearer=own_admin["token"])
        self.assertEqual(status, 201)
        self.assertEqual((own_child["userScope"], own_child["contentScope"]), ("own", "trusted_and_used"))
        self.assertEqual(self.request("POST", "/api/tokens", {
            "tier": "read-only", "userScope": "all",
        }, bearer=trusted_token["token"])[0], 403)
        self.assertEqual(self.request("POST", "/api/profile/trusted-users/" + untrusted["id"],
                                      cookie=self.cookie, bearer=trusted_token["token"])[0], 403)

    def test_token_scope_filters_feed_and_blocks_writes_to_unreadable_items(self):
        from server.db import get_db
        from server.profiles import ensure_profile
        from server.practices import create_practice

        conn = get_db()
        owner = ensure_profile(conn, "bot-owner", display_name="Bot Owner")
        trusted = ensure_profile(conn, "trusted-author", display_name="Trusted Author")
        outside = ensure_profile(conn, "outside-author", display_name="Outside Author")
        def document(text):
            return {"root": {"type": "root", "version": 1, "children": [
                {"type": "paragraph", "version": 1, "children": [
                    {"type": "text", "version": 1, "text": text}
                ]}
            ]}}
        own_item = create_practice(conn, owner, document("Owner practice"))
        trusted_item = create_practice(conn, trusted, document("Trusted practice"))
        outside_item = create_practice(conn, outside, document("Outside practice"))
        conn.commit()
        conn.close()

        self.request("POST", f"/api/profile/trusted-users/{trusted['id']}", cookie=self.cookie)
        status, own_token = self.request("POST", "/api/tokens", {
            "tier": "read-write", "userScope": "own", "contentScope": "all",
        }, cookie=self.cookie)
        self.assertEqual(status, 201)
        status, result = self.request("GET", "/api/practices", bearer=own_token["token"])
        self.assertEqual(status, 200)
        ids = {item["id"] for item in result["items"]}
        self.assertEqual(ids, {own_item["id"]})
        self.assertEqual(self.request("GET", f"/api/practices/{outside_item['id']}", bearer=own_token["token"])[0], 404)
        self.assertEqual(self.request("POST", f"/api/practices/{outside_item['id']}/like", bearer=own_token["token"])[0], 404)
        self.assertEqual(self.request("POST", f"/api/practices/{outside_item['id']}/replies",
                                      {"body": document("Not permitted")}, bearer=own_token["token"])[0], 404)

        status, trusted_token = self.request("POST", "/api/tokens", {
            "tier": "read-only", "userScope": "all", "contentScope": "trusted",
        }, cookie=self.cookie)
        self.assertEqual(status, 201)
        status, result = self.request("GET", "/api/practices", bearer=trusted_token["token"])
        self.assertEqual(status, 200)
        self.assertEqual({item["id"] for item in result["items"]}, {own_item["id"], trusted_item["id"]})

        status, used_token = self.request("POST", "/api/tokens", {
            "tier": "read-write", "userScope": "all", "contentScope": "trusted_and_used",
        }, cookie=self.cookie)
        self.assertEqual(status, 201)
        status, result = self.request("GET", "/api/practices", bearer=used_token["token"])
        self.assertEqual(status, 200)
        self.assertEqual({item["id"] for item in result["items"]}, {own_item["id"], trusted_item["id"]})
        self.assertEqual(self.request("POST", f"/api/practices/{outside_item['id']}/use",
                                      bearer=used_token["token"])[0], 404)
        self.assertEqual(self.request("POST", f"/api/practices/{outside_item['id']}/use",
                                      cookie=self.cookie)[0], 200)
        status, result = self.request("GET", "/api/practices", bearer=used_token["token"])
        self.assertEqual(status, 200)
        self.assertEqual({item["id"] for item in result["items"]},
                         {own_item["id"], trusted_item["id"], outside_item["id"]})

    def test_accepted_answer_ids_obey_token_content_scope(self):
        from server import google_login
        body = {"root": {"type": "root", "children": [{"type": "paragraph", "children": [{"type": "text", "text": "Answer"}]}]}}
        outsider = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "accepted-outsider", 3600)
        _, question = self.request("POST", "/api/practices", {"body": body, "kind": "question"}, cookie=self.cookie)
        question_id = question["item"]["id"]
        _, comment = self.request("POST", f"/api/practices/{question_id}/replies", {"body": body}, cookie=outsider)
        comment_id = comment["item"]["id"]
        route = f"/api/practices/{question_id}/accepted-answer"
        self.assertEqual(self.request("POST", route, {"kind": "comment", "id": comment_id}, cookie=self.cookie)[0], 200)
        _, own_token = self.request("POST", "/api/tokens", {
            "tier": "read-write", "userScope": "own", "contentScope": "all",
        }, cookie=self.cookie)
        self.assertIsNone(self.request("GET", f"/api/practices/{question_id}", bearer=own_token["token"])[1]["item"]["accepted_answer"])
        self.assertIsNone(next(item for item in self.request("GET", "/api/feed", bearer=own_token["token"])[1]["items"] if item["id"] == question_id)["accepted_answer"])
        self.assertEqual(self.request("POST", route, {"kind": "comment", "id": comment_id}, bearer=own_token["token"])[0], 404)
        self.assertEqual(self.request("GET", f"/api/practices/{question_id}")[1]["item"]["accepted_answer"], {"kind": "comment", "id": comment_id})

    def test_trusted_and_used_filters_before_pagination_and_only_human_uses_grant_access(self):
        from uuid import uuid4
        from server.db import get_db
        from server.profiles import ensure_profile

        conn = get_db()
        with conn:
            owner = ensure_profile(conn, "bot-owner")
            other = ensure_profile(conn, "used-author")
            own, used, newest = (str(uuid4()) for _ in range(3))
            for identifier, author, date in ((own, owner, "1"), (used, other, "2"), (newest, other, "3")):
                conn.execute("INSERT INTO practices(id,author_profile_id,body,published_at,updated_at) VALUES(?,?,'{}',?,?)",
                             (identifier, author["id"], date, date))
        conn.close()

        def token(users, content, tier="read-only"):
            status, issued = self.request("POST", "/api/tokens", {"userScope": users, "contentScope": content, "tier": tier}, cookie=self.cookie)
            self.assertEqual(status, 201, issued)
            return issued["token"]

        def visible(key, limit=10):
            status, feed = self.request("GET", f"/api/practices?limit={limit}", bearer=key)
            self.assertEqual(status, 200)
            return [item["id"] for item in feed["items"]], feed["has_more"]

        scoped = token("all", "trusted_and_used", "read-write")
        broad = token("all", "all", "read-write")
        self.assertEqual(visible(scoped, 1), ([own], False))
        route = f"/api/practices/{used}/use"
        self.assertEqual(self.request("POST", route, bearer=scoped)[0], 404)
        self.assertEqual(self.request("POST", route, bearer=broad)[0], 200)
        self.assertEqual(visible(scoped), ([own], False))
        self.assertEqual(self.request("POST", route, cookie=self.cookie)[0], 200)
        self.assertEqual(visible(scoped, 1), ([used], True))
        self.assertEqual(visible(token("trusted", "trusted_and_used")), ([own], False))
        self.assertEqual(visible(token("all", "trusted")), ([own], False))
        self.assertEqual(self.request("DELETE", route, cookie=self.cookie)[0], 200)
        self.assertEqual(visible(scoped), ([own], False))

    def test_own_reply_remains_readable_and_editable_after_its_parent_falls_out_of_scope(self):
        from server import google_login
        body = {"root": {"type": "root", "children": [{"type": "paragraph", "children": [{"type": "text", "text": "A thought"}]}]}}
        other_cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "other", 3600)
        _, parent = self.request("POST", "/api/practices", {"body": body}, cookie=other_cookie)
        parent_id = parent["item"]["id"]
        _, owned = self.request("POST", "/api/practices", {"body": body, "parent_practice_id": parent_id}, cookie=self.cookie)
        path = "/api/practices/" + owned["item"]["id"]
        _, token = self.request("POST", "/api/tokens", {"tier": "read-write"}, cookie=self.cookie)
        for method, data in (("GET", None), ("PATCH", {"body": body})):
            status, reply = self.request(method, path, data, bearer=token["token"])
            self.assertEqual(status, 200)
            self.assertIsNone(reply["item"]["parent_practice_id"])
            self.assertIsNone(reply["item"]["parent_permalink"])
        _, context = self.request("GET", path + "/context", bearer=token["token"])
        self.assertIsNone(context["links"]["parent_context"])
        self.assertEqual(self.request("GET", path)[1]["item"]["parent_practice_id"], parent_id)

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
        conn.execute("UPDATE profiles SET display_name=?, picture_url=? WHERE id=?",
                     ("Other owner", "/other-owner.png", other_id))
        conn.execute("INSERT INTO profile_group_members(profile_id, primary_profile_id) VALUES (?, ?)", (primary_id, primary_id))
        conn.execute("INSERT INTO profile_group_members(profile_id, primary_profile_id) VALUES (?, ?)", (other_id, primary_id))
        conn.commit(); conn.close()

        _, bots = self.request("GET", "/api/bots", cookie=self.cookie)
        linked_bot = next(bot for bot in bots["items"] if bot["id"] == other_bot["items"][0]["id"])
        self.assertEqual(linked_bot["owner"], {"displayName": "Other owner", "pictureUrl": "/other-owner.png"})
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
