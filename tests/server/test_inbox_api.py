import importlib
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path


class InboxApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        os.environ["OPEN_PRACTICES_DB"] = str(Path(self.temp.name) / "inbox.sqlite")
        import server.server as server_module
        self.module = importlib.reload(server_module)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), self.module.Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"
        from server import google_login
        self.owner_cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "inbox-owner", 3600)
        self.actor_cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "inbox-actor", 3600)
        self.body = {"root": {"type": "root", "children": [
            {"type": "paragraph", "children": [{"type": "text", "text": "A reusable review practice."}]}
        ]}}

    def tearDown(self):
        self.httpd.shutdown()
        self.thread.join()
        self.httpd.server_close()
        self.temp.cleanup()
        os.environ.pop("OPEN_PRACTICES_DB", None)

    def request(self, method, path, data=None, *, cookie=None, bearer=None, origin=None):
        raw = None if data is None else json.dumps(data).encode()
        headers = {"Origin": origin or self.base}
        if cookie:
            headers["Cookie"] = cookie
        if bearer:
            headers["Authorization"] = "Bearer " + bearer
        if raw is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=raw, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req) as response:
                body = response.read()
                return response.status, json.loads(body) if body else None
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    def test_inbox_returns_incoming_reactions_comments_and_replies(self):
        _, practice = self.request("POST", "/api/practices", {"body": self.body}, cookie=self.owner_cookie)
        practice_id = practice["item"]["id"]
        _, comment = self.request("POST", f"/api/practices/{practice_id}/replies", {"body": self.body}, cookie=self.actor_cookie)
        comment_id = comment["item"]["id"]
        self.request("POST", f"/api/practices/{practice_id}/like", cookie=self.actor_cookie)
        self.request("POST", f"/api/practices/{practice_id}/use", cookie=self.actor_cookie)
        _, owner_comment = self.request("POST", f"/api/practices/{practice_id}/replies", {"body": self.body}, cookie=self.owner_cookie)
        self.request("POST", f"/api/replies/{owner_comment['item']['id']}/like", cookie=self.actor_cookie)

        status, result = self.request("GET", "/api/inbox", cookie=self.owner_cookie)
        self.assertEqual(status, 200)
        self.assertIsNone(result["nextCursor"])
        items = result["items"]
        self.assertEqual({item["kind"] for item in items}, {"like", "use", "comment"})
        self.assertEqual(len(items), 4)
        self.assertTrue(all(item["actorName"] for item in items))
        comment_item = next(item for item in items if item["kind"] == "comment")
        self.assertEqual(comment_item["excerpt"], "A reusable review practice.")
        self.assertEqual(comment_item["url"], f"/practices/{practice_id}?reply={comment_id}")
        self.assertEqual(sum("comment" in item["targetLabel"].lower() for item in items), 1)

    def test_artifact_activity_links_to_the_response_and_honors_removals(self):
        status, artifact = self.request("POST", "/api/artifacts", {
            "category": "bundle", "title": "Review tools", "instructions": json.dumps(self.body)
        }, cookie=self.owner_cookie)
        self.assertEqual(status, 201)
        artifact_id = artifact["item"]["id"]
        path = f"/api/artifacts/{artifact_id}"
        _, owner_comment = self.request("POST", path + "/comments", {"body": self.body}, cookie=self.owner_cookie)
        _, response = self.request("POST", path + "/comments", {
            "body": self.body, "reply_to_id": owner_comment["item"]["id"]
        }, cookie=self.actor_cookie)
        _, linked = self.request("POST", "/api/practices", {
            "body": self.body, "subject_artifact_id": artifact_id
        }, cookie=self.actor_cookie)
        self.request("POST", path + "/use", cookie=self.owner_cookie)
        self.request("POST", path + "/like", cookie=self.actor_cookie)
        self.request("DELETE", path + "/like", cookie=self.actor_cookie)

        items = self.request("GET", "/api/inbox", cookie=self.owner_cookie)[1]["items"]
        self.assertEqual(len(items), 2)
        self.assertEqual({item["kind"] for item in items}, {"reply"})
        self.assertEqual({item["url"] for item in items}, {
            f"/practices/{linked['item']['id']}", f"/artifacts/{artifact_id}?reply={response['item']['id']}"
        })
        self.request("DELETE", f"{path}/comments/{response['item']['id']}", cookie=self.actor_cookie)
        self.assertEqual(len(self.request("GET", "/api/inbox", cookie=self.owner_cookie)[1]["items"]), 1)

    def test_inbox_requires_auth_and_accepts_scoped_read_tokens(self):
        self.assertEqual(self.request("GET", "/api/inbox")[0], 401)
        _, token = self.request("POST", "/api/tokens", {
            "tier": "read-only", "userScope": "own", "contentScope": "all"
        }, cookie=self.owner_cookie)
        self.assertEqual(self.request("GET", "/api/inbox", bearer=token["token"])[0], 200)
        self.assertEqual(self.request("GET", "/api/inbox", bearer="invalid")[0], 401)
        self.assertEqual(self.request("POST", "/api/inbox", cookie=self.owner_cookie)[0], 405)

    def test_open_marks_activity_seen_but_get_and_tokens_do_not(self):
        _, practice = self.request("POST", "/api/practices", {"body": self.body}, cookie=self.owner_cookie)
        practice_id = practice["item"]["id"]
        self.request("POST", f"/api/practices/{practice_id}/like", cookie=self.actor_cookie)
        self.assertEqual(self.request("GET", "/api/profile/inbox-status", cookie=self.owner_cookie),
                         (200, {"hasUnread": True}))
        _, token = self.request("POST", "/api/tokens", {
            "tier": "read-only", "userScope": "own", "contentScope": "all"
        }, cookie=self.owner_cookie)
        self.assertEqual(self.request("GET", "/api/inbox", bearer=token["token"])[0], 200)
        self.assertEqual(self.request("GET", "/api/profile/inbox-status", cookie=self.owner_cookie)[1], {"hasUnread": True})
        opened = self.request("POST", "/api/inbox/open", cookie=self.owner_cookie)
        self.assertEqual(opened[0], 200)
        self.assertEqual(opened[1]["items"][0]["kind"], "like")
        self.assertEqual(self.request("GET", "/api/profile/inbox-status", cookie=self.owner_cookie)[1], {"hasUnread": False})
        self.assertEqual(self.request("POST", "/api/inbox/open", bearer=token["token"])[0], 403)
        self.assertEqual(self.request("POST", "/api/inbox/open", cookie=self.owner_cookie, origin="https://other.example")[0], 403)

    def test_reapplied_reaction_is_unread_after_it_was_opened(self):
        _, practice = self.request("POST", "/api/practices", {"body": self.body}, cookie=self.owner_cookie)
        path = f"/api/practices/{practice['item']['id']}/like"
        self.request("POST", path, cookie=self.actor_cookie)
        self.request("POST", "/api/inbox/open", cookie=self.owner_cookie)
        self.assertEqual(self.request("GET", "/api/profile/inbox-status", cookie=self.owner_cookie)[1], {"hasUnread": False})
        self.request("DELETE", path, cookie=self.actor_cookie)
        self.request("POST", path, cookie=self.actor_cookie)
        self.assertEqual(self.request("GET", "/api/profile/inbox-status", cookie=self.owner_cookie)[1], {"hasUnread": True})

    def test_read_state_survives_linked_login_and_primary_switch(self):
        from server import google_login
        from server.db import get_db

        sibling_cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "inbox-sibling", 3600)
        _, practice = self.request("POST", "/api/practices", {"body": self.body}, cookie=self.owner_cookie)
        self.request("POST", f"/api/practices/{practice['item']['id']}/like", cookie=self.actor_cookie)
        _, sibling_practice = self.request("POST", "/api/practices", {"body": self.body}, cookie=sibling_cookie)
        sibling_id = sibling_practice["item"]["author"]["id"]

        conn = get_db()
        owner_id = practice["item"]["author"]["id"]
        conn.execute("INSERT INTO profile_group_members(profile_id,primary_profile_id) VALUES(?,?)", (owner_id, owner_id))
        conn.execute("INSERT INTO profile_group_members(profile_id,primary_profile_id) VALUES(?,?)", (sibling_id, owner_id))
        conn.commit()
        conn.close()

        self.assertEqual(self.request("GET", "/api/profile/inbox-status", cookie=sibling_cookie)[1], {"hasUnread": True})
        self.request("POST", "/api/inbox/open", cookie=self.owner_cookie)
        self.assertEqual(self.request("GET", "/api/profile/inbox-status", cookie=sibling_cookie)[1], {"hasUnread": False})

        conn = get_db()
        conn.execute("UPDATE profile_group_members SET primary_profile_id=? WHERE profile_id IN (?,?)",
                     (sibling_id, owner_id, sibling_id))
        conn.commit()
        conn.close()
        self.assertEqual(self.request("GET", "/api/profile/inbox-status", cookie=sibling_cookie)[1], {"hasUnread": False})

        conn = get_db()
        conn.execute("DELETE FROM profile_group_members WHERE profile_id=?", (owner_id,))
        conn.commit()
        conn.close()
        self.assertEqual(self.request("GET", "/api/profile/inbox-status", cookie=sibling_cookie)[1], {"hasUnread": False})

    def test_human_inbox_includes_linked_profiles_but_token_uses_original_owner(self):
        from server import google_login
        from server.db import get_db
        from server.profiles import ensure_profile

        sibling_cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "inbox-sibling", 3600)
        _, sibling_practice = self.request("POST", "/api/practices", {"body": self.body}, cookie=sibling_cookie)
        sibling_id = sibling_practice["item"]["author"]["id"]
        practice_id = sibling_practice["item"]["id"]
        self.request("POST", f"/api/practices/{practice_id}/like", cookie=self.actor_cookie)

        conn = get_db()
        owner = ensure_profile(conn, "inbox-owner")
        conn.execute("INSERT INTO profile_group_members(profile_id,primary_profile_id) VALUES(?,?)",
                     (sibling_id, owner["id"]))
        conn.commit()
        conn.close()

        human_items = self.request("GET", "/api/inbox", cookie=self.owner_cookie)[1]["items"]
        self.assertTrue(any(item["kind"] == "like" and item["url"] == f"/practices/{practice_id}" for item in human_items))
        _, token = self.request("POST", "/api/tokens", {
            "tier": "read-only", "userScope": "all", "contentScope": "all"
        }, cookie=self.owner_cookie)
        token_items = self.request("GET", "/api/inbox", bearer=token["token"])[1]["items"]
        self.assertFalse(any(item["url"] == f"/practices/{practice_id}" for item in token_items))

    def test_scoped_token_only_shows_activity_from_trusted_profiles(self):
        from server.db import get_db
        from server.profiles import ensure_profile

        _, practice = self.request("POST", "/api/practices", {"body": self.body}, cookie=self.owner_cookie)
        practice_id = practice["item"]["id"]
        conn = get_db()
        trusted = ensure_profile(conn, "inbox-trusted", display_name="Trusted contributor")
        untrusted = ensure_profile(conn, "inbox-untrusted", display_name="Untrusted contributor")
        conn.commit()
        conn.close()
        self.request("POST", f"/api/profile/trusted-users/{trusted['id']}", cookie=self.owner_cookie)
        conn = get_db()
        for index, profile in enumerate((trusted, untrusted)):
            conn.execute("INSERT INTO practice_reactions(profile_id,target_type,target_id,reaction,created_at) VALUES(?,?,?,?,?)",
                         (profile["id"], "practice", practice_id, "like", f"2026-01-01T00:0{index}:00.000Z"))
        conn.commit()
        conn.close()
        _, token = self.request("POST", "/api/tokens", {
            "tier": "read-only", "userScope": "all", "contentScope": "trusted"
        }, cookie=self.owner_cookie)

        items = self.request("GET", "/api/inbox", bearer=token["token"])[1]["items"]
        self.assertEqual([(item["kind"], item["actorName"]) for item in items], [("like", "Trusted contributor")])

    def test_inbox_paginates_with_an_opaque_cursor(self):
        from server.db import get_db
        _, practice = self.request("POST", "/api/practices", {"body": self.body}, cookie=self.owner_cookie)
        practice_id = practice["item"]["id"]
        import uuid
        conn = get_db()
        for index in range(31):
            profile_id = str(uuid.uuid4())
            conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES(?,?,?)",
                         (profile_id, f"inbox-commenter-{index}", f"Commenter {index}"))
            comment_id = str(uuid.uuid4())
            stamp = "2026-01-01T00:00:00.000Z"
            conn.execute("INSERT INTO practice_replies(id,practice_id,author_profile_id,body,published_at,updated_at) VALUES(?,?,?,?,?,?)",
                         (comment_id, practice_id, profile_id, json.dumps(self.body), stamp, stamp))
        conn.commit()
        conn.close()
        page = self.request("GET", "/api/inbox", cookie=self.owner_cookie)[1]
        self.assertEqual(len(page["items"]), 30)
        self.assertTrue(page["nextCursor"])
        next_page = self.request("GET", "/api/inbox?cursor=" + page["nextCursor"], cookie=self.owner_cookie)
        self.assertEqual(next_page[0], 200)
        self.assertEqual(len(next_page[1]["items"]), 1)
        self.assertNotEqual(page["items"][0]["id"], next_page[1]["items"][0]["id"])
        combined = [item["id"] for item in page["items"] + next_page[1]["items"]]
        self.assertEqual(len(combined), len(set(combined)))
        self.assertEqual(self.request("GET", "/api/inbox?cursor=invalid", cookie=self.owner_cookie)[0], 400)


if __name__ == "__main__":
    unittest.main()
