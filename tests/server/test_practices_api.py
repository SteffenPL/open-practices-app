import importlib
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from pathlib import Path


class PracticesApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        os.environ["OPEN_PRACTICES_DB"] = str(Path(self.temp.name) / "practices.sqlite")
        import server.server as server_module
        self.module = importlib.reload(server_module)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), self.module.Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.thread.join()
        self.httpd.server_close()
        self.temp.cleanup()
        os.environ.pop("OPEN_PRACTICES_DB", None)

    def request(self, method, path, data=None, cookie=None, bearer=None, auth_header=None):
        raw = None if data is None else json.dumps(data).encode()
        headers = {"Origin": self.base}
        if cookie:
            headers["Cookie"] = cookie
        if bearer:
            headers["Authorization"] = "Bearer " + bearer
        if auth_header is not None:
            headers["Authorization"] = auth_header
        if raw is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=raw, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req) as response:
                raw_response = response.read()
                return response.status, json.loads(raw_response) if raw_response else None
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    def test_questions_are_persisted_and_listed_separately(self):
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "question-author", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "How do you organize research notes?"}]}]}}
        status, result = self.request("POST", "/api/practices", {"body": body, "kind": "question"}, cookie)
        self.assertEqual(status, 201)
        question = result["item"]
        self.assertEqual(question["kind"], "question")
        self.assertEqual(self.request("GET", "/api/practices?kind=question")[1]["items"][0]["id"], question["id"])
        self.assertEqual(self.request("GET", "/api/practices?kind=practice")[1]["items"], [])
        self.assertEqual(self.request("GET", "/api/practices/" + question["id"])[1]["item"]["kind"], "question")

    def test_question_owner_can_accept_replace_and_clear_a_live_answer(self):
        from server import google_login
        owner = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "accepted-owner", 3600)
        other = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "accepted-other", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "An answer"}]}]}}
        _, question_result = self.request("POST", "/api/practices", {"body": body, "kind": "question"}, owner)
        question = question_result["item"]
        _, comment_result = self.request("POST", f"/api/practices/{question['id']}/replies", {"body": body}, other)
        comment_id = comment_result["item"]["id"]
        _, child_result = self.request("POST", "/api/practices", {"body": body, "parent_practice_id": question["id"]}, other)
        child_id = child_result["item"]["id"]
        _, standalone_result = self.request("POST", "/api/practices", {"body": body}, other)
        endpoint = f"/api/practices/{question['id']}/accepted-answer"

        self.assertEqual(self.request("POST", endpoint, {"kind": "comment", "id": comment_id}, other)[0], 404)
        self.assertEqual(self.request("POST", endpoint, {"kind": "comment", "id": "00000000-0000-0000-0000-000000000000"}, owner)[0], 404)
        self.assertEqual(self.request("POST", endpoint, {"kind": "practice", "id": standalone_result["item"]["id"]}, owner)[0], 404)
        accepted = {"kind": "comment", "id": comment_id}
        self.assertEqual(self.request("POST", endpoint, accepted, owner), (200, {"accepted_answer": accepted}))
        self.assertEqual(self.request("GET", "/api/practices?kind=question")[1]["items"][0]["accepted_answer"], accepted)
        practice_answer = {"kind": "practice", "id": child_id}
        self.assertEqual(self.request("POST", endpoint, practice_answer, owner), (200, {"accepted_answer": practice_answer}))
        self.assertEqual(self.request("DELETE", f"/api/practices/{question['id']}/replies/{comment_id}", cookie=other)[0], 204)
        self.assertEqual(self.request("GET", f"/api/practices/{question['id']}")[1]["item"]["accepted_answer"], practice_answer)
        self.assertEqual(self.request("DELETE", f"/api/practices/{child_id}", cookie=other)[0], 204)
        self.assertIsNone(self.request("GET", f"/api/practices/{question['id']}")[1]["item"]["accepted_answer"])
        self.assertEqual(self.request("POST", endpoint, {"kind": None, "id": None}, owner), (200, {"accepted_answer": None}))

        _, second_question = self.request("POST", "/api/practices", {"body": body, "kind": "question"}, owner)
        _, second_comment = self.request("POST", f"/api/practices/{second_question['item']['id']}/replies", {"body": body}, other)
        second_endpoint = f"/api/practices/{second_question['item']['id']}/accepted-answer"
        self.assertEqual(self.request("POST", second_endpoint, {"kind": "comment", "id": second_comment["item"]["id"]}, owner)[0], 200)
        self.assertEqual(self.request("DELETE", f"/api/practices/{second_question['item']['id']}", cookie=owner)[0], 204)
        from server.db import get_db
        with get_db() as conn:
            self.assertIsNone(conn.execute("SELECT 1 FROM practice_accepted_answers WHERE practice_id=?", (second_question["item"]["id"],)).fetchone())

    def test_local_profile_picture_upload_and_removal(self):
        import base64
        from server import google_login
        from server.db import get_db
        from server.profiles import ensure_profile
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "avatar-owner", 3600)
        encoded = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg=="
        upload = {"pictureUrl": "data:image/png;base64," + encoded}
        self.assertEqual(self.request("PATCH", "/api/profile", upload)[0], 401)
        status, profile = self.request("PATCH", "/api/profile", upload, cookie)
        self.assertEqual(status, 200)
        path = profile["pictureUrl"]
        self.assertRegex(path, r"^/api/profile-pictures/[0-9a-f]{64}\.png$")
        self.assertEqual(self.request("GET", "/api/profile/" + profile["id"])[1]["pictureUrl"], path)
        with urllib.request.urlopen(self.base + path) as image:
            self.assertEqual(image.headers["Content-Type"], "image/png")
            self.assertEqual(image.read(), base64.b64decode(encoded))
        self.assertEqual(self.request("PATCH", "/api/profile", {"pictureUrl": "data:image/png;base64,bad"}, cookie)[0], 400)
        self.assertEqual(self.request("GET", "/api/profile", cookie=cookie)[1]["pictureUrl"], path)
        self.assertIsNone(self.request("PATCH", "/api/profile", {"pictureUrl": None}, cookie)[1]["pictureUrl"])
        with self.assertRaises(urllib.error.HTTPError) as removed:
            urllib.request.urlopen(self.base + path)
        self.assertEqual(removed.exception.code, 404)
        with get_db() as conn:
            self.assertIsNone(ensure_profile(conn, "avatar-owner", picture_url="https://example.test/google.png")["picture_url"])

    def test_mixed_feed_and_optional_agent_selections(self):
        from server import google_login
        from urllib.parse import urlencode
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "feed-author", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "Check a patch."}]}]}}
        agents = ["codex", "claude"]
        practice = {"body": body, "agents": agents + ["codex"]}
        self.assertEqual(self.request("POST", "/api/practices", {**practice, "agents": ["unknown"]}, cookie)[0], 400)
        status, result = self.request("POST", "/api/practices", practice, cookie)
        self.assertEqual(status, 201)
        practice_url = "/api/practices/" + result["item"]["id"]
        self.assertEqual(self.request("PATCH", practice_url, {"body": body}, cookie)[1]["item"]["agents"], agents)
        for category in ("skill", "bundle"):
            artifact = {"category": category, "title": "Check", "description": "Review a patch",
                        "instructions": json.dumps(body), "agents": agents}
            status, result = self.request("POST", "/api/artifacts", artifact, cookie)
            self.assertEqual(status, 201, result)
            artifact_url = "/api/artifacts/" + result["item"]["id"]
        path = "/api/feed?limit=1"
        for kind in ("bundle", "skill", "practice"):
            status, page = self.request("GET", path)
            self.assertEqual(status, 200)
            self.assertEqual(len(page["items"]), 1)
            item = page["items"][0]
            self.assertEqual(item.get("category", "practice"), kind)
            self.assertEqual(item["agents"], agents)
            self.assertEqual(page["has_more"], kind != "practice")
            path = "/api/feed?" + urlencode({"limit": 1, "before": item["published_at"], "before_id": item["id"]})
        self.assertEqual(self.request("PATCH", artifact_url, {**artifact, "agents": []}, cookie)[0], 200)
        self.assertEqual(self.request("GET", artifact_url + "?detail=1")[1]["item"]["agents"], [])
        self.assertEqual(self.request("PATCH", practice_url, {"body": body, "agents": []}, cookie)[1]["item"]["agents"], [])
        self.assertEqual(len(self.request("GET", "/api/practices")[1]["items"]), 1)

    def test_feed_pages_through_1000_practices_with_tied_timestamps(self):
        from server.db import get_db
        from urllib.parse import urlencode

        ids = [f"12345678-1234-4234-8234-{i:012d}" for i in reversed(range(1000))]
        timestamp = "2026-12-07T10:00:00Z"
        with get_db() as conn:
            conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES('writer','writer','Ada')")
            conn.executemany(
                "INSERT INTO practices(id,author_profile_id,body,published_at,updated_at) VALUES(?,'writer',?,?,?)",
                [(practice_id, '{"root":{"children":[]}}', timestamp, timestamp) for practice_id in ids],
            )

        path = "/api/practices"
        for start in range(0, len(ids), 20):
            status, page = self.request("GET", path)
            self.assertEqual(status, 200)
            self.assertEqual([item["id"] for item in page["items"]], ids[start:start + 20])
            self.assertEqual(page["has_more"], start + 20 < len(ids))
            last = page["items"][-1]
            path = "/api/practices?" + urlencode({"before": last["published_at"], "before_id": last["id"]})

    def test_publish_persists_author_and_time_and_public_read(self):
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "practice-author", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "A useful practice."}]}]}}
        status, result = self.request("POST", "/api/practices", {"body": body}, cookie)
        self.assertNotEqual(status, 400, result)
        self.assertEqual(status, 201)
        item = result["item"]
        self.assertEqual(item["body"]["root"]["type"], "root")
        self.assertEqual(item["body"]["root"]["children"][0]["children"][0]["text"], "A useful practice.")
        self.assertTrue(item["author"]["id"])
        self.assertTrue(item["published_at"])
        self.assertIn("/", item["permalink"])
        self.assertEqual(self.request("GET", "/api/practices")[1]["items"][0]["id"], item["id"])
        self.assertEqual(self.request("GET", "/api/practices/" + item["id"])[1]["item"]["id"], item["id"])
        reply = self.request("POST", f"/api/practices/{item['id']}/replies", {"body": body}, cookie)
        self.assertEqual(reply[0], 201, reply[1])
        feed_item = self.request("GET", "/api/practices")[1]["items"][0]
        self.assertEqual(feed_item["reply_count"], 1)

    def test_artifact_permalink_publishes_and_agent_context_returns_its_current_label(self):
        from server import google_login
        from server.db import get_db
        profile = "11111111-1111-4111-8111-111111111111"
        artifact = "22222222-2222-4222-8222-222222222222"
        conn = get_db()
        conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES(?,?,?)", (profile, "citation-author", "Ada"))
        conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug) VALUES(?,?,?,?,?)", (artifact, profile, "skill", "Review a patch", "review-a-patch"))
        conn.commit()
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "citation-author", 3600)
        body = {"root": {"type": "root", "children": [{"type": "paragraph", "children": [{"type": "link", "title": "open-practices:artifact-citation", "url": "/artifacts/" + artifact, "children": [{"type": "text", "text": "@" + profile + "/skills/old-title"}]}]}]}}
        status, result = self.request("POST", "/api/practices", {"body": body}, cookie)
        self.assertEqual(status, 201, result)
        practice_id = result["item"]["id"]
        status, context = self.request("GET", "/api/practices/" + practice_id + "/context")
        self.assertEqual(status, 200)
        self.assertIn("@" + profile + "/skills/review-a-patch", context["text"])
        self.assertEqual(context["artifact_citations"], [{
            "id": artifact,
            "title": "Review a patch",
            "category": "skill",
            "label": "@" + profile + "/skills/review-a-patch",
            "permalink": "/artifacts/" + artifact,
        }])

    def test_artifact_cards_support_reactions_and_discussion_comments(self):
        from server import google_login
        from server.db import get_db
        profile_id = "12121212-1212-4212-8212-121212121212"
        artifact_id = "23232323-2323-4232-8232-232323232323"
        conn = get_db()
        conn.execute("INSERT INTO profiles(id, google_subject, display_name) VALUES (?, 'artifact-reader', 'Ada')", (profile_id,))
        conn.execute("INSERT INTO artifacts(id, profile_id, category, title, slug, description, instructions) VALUES (?, ?, 'skill', 'Review a patch', 'review-a-patch', 'Review changes carefully.', '{}')", (artifact_id, profile_id))
        conn.commit()
        conn.close()
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "artifact-reader", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "I use this Skill to review changes."}]}]}}

        status, detail = self.request("GET", f"/api/artifacts/{artifact_id}?detail=1")
        self.assertEqual(status, 200)
        self.assertEqual(detail["item"]["comment_count"], 0)
        self.assertEqual(detail["replies"], [])
        _, anonymous_actions = self.request("GET", f"/api/artifacts/{artifact_id}?actions=1")
        self.assertFalse(anonymous_actions["item"]["viewer_can_edit"])
        self.assertNotIn("instructions", anonymous_actions["item"])
        _, owner_actions = self.request("GET", f"/api/artifacts/{artifact_id}?actions=1", cookie=cookie)
        self.assertTrue(owner_actions["item"]["viewer_can_edit"])
        self.assertTrue(owner_actions["item"]["viewer_can_react"])
        self.assertNotIn("replies", owner_actions)
        self.assertEqual(self.request("POST", f"/api/artifacts/{artifact_id}/like", cookie=cookie)[1]["count"], 1)
        self.assertEqual(self.request("POST", f"/api/artifacts/{artifact_id}/use", cookie=cookie)[1]["count"], 1)

        status, comment = self.request("POST", f"/api/artifacts/{artifact_id}/comments", {"body": body}, cookie)
        self.assertEqual(status, 201, comment)
        comment_id = comment["item"]["id"]
        status, detail = self.request("GET", f"/api/artifacts/{artifact_id}?detail=1")
        self.assertEqual(status, 200)
        self.assertEqual(detail["item"]["like_count"], 1)
        self.assertEqual(detail["item"]["use_count"], 1)
        self.assertEqual(detail["item"]["comment_count"], 1)
        self.assertEqual(detail["replies"][0]["id"], comment_id)
        changed = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "A revised comment."}]}]}}
        status, edited = self.request("PATCH", f"/api/artifacts/{artifact_id}/comments/{comment_id}", {"body": changed}, cookie)
        self.assertEqual(status, 200, edited)
        self.assertEqual(self.request("DELETE", f"/api/artifacts/{artifact_id}/comments/{comment_id}", cookie=cookie)[0], 204)

    def test_write_requires_session_same_origin_and_nonempty_body(self):
        self.assertEqual(self.request("POST", "/api/practices", {"body": {} })[0], 401)
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "practice-author", 3600)
        self.assertEqual(self.request("POST", "/api/practices", {"body": {}}, cookie)[0], 400)
        self.assertEqual(self.request("GET", "/api/practices")[1], {"items": [], "has_more": False})

    def test_rich_content_is_sanitized_and_image_only_content_is_allowed(self):
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "rich-author", 3600)
        image_body = {"root": {"type": "root", "version": 1, "children": [{"type": "image", "version": 1, "src": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l6sAAAAASUVORK5CYII=", "altText": "diagram", "unexpected": "discard me"}], "unexpected": "discard me"}}
        import base64
        # A normal uploaded raster can exceed the limit for remote URL strings.
        image_body["root"]["children"][0]["src"] = "data:image/png;base64," + base64.b64encode(
            b"\x89PNG\r\n\x1a\n" + bytes(3_000_000 - 8)
        ).decode()
        status, result = self.request("POST", "/api/practices", {"body": image_body}, cookie)
        self.assertEqual(status, 201, result)
        image_node = result["item"]["body"]["root"]["children"][0]
        self.assertEqual(image_node["altText"], "diagram")
        self.assertNotIn("unexpected", image_node)
        practice_body = {"root": {"type": "root", "children": [{"type": "paragraph", "children": [{"type": "text", "text": "Discussion start"}]}]}}
        _, parent = self.request("POST", "/api/practices", {"body": practice_body}, cookie)
        reply_status, reply_result = self.request("POST", f"/api/practices/{parent['item']['id']}/replies", {"body": image_body}, cookie)
        self.assertEqual(reply_status, 201, reply_result)
        self.assertEqual(reply_result["item"]["body"]["root"]["children"][0]["type"], "image")
        # The image is exactly divisible into base64 triplets; append one decoded byte.
        image_body["root"]["children"][0]["src"] += "AA=="
        self.assertEqual(self.request("POST", "/api/practices", {"body": image_body}, cookie)[0], 400)
        bad_body = {"root": {"type": "root", "children": [{"type": "link", "url": "javascript:alert(1)", "children": [{"type": "text", "text": "unsafe"}]}]}}
        self.assertEqual(self.request("POST", "/api/practices", {"body": bad_body}, cookie)[0], 400)

    def test_replies_are_flat_and_linked_practices_have_parent_permalinks(self):
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "discussion-author", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "A practice."}]}]}}
        _, original = self.request("POST", "/api/practices", {"body": body}, cookie)
        parent_id = original["item"]["id"]
        first = self.request("POST", f"/api/practices/{parent_id}/replies", {"body": body}, cookie)
        self.assertEqual(first[0], 201)
        first_reply = first[1]["item"]
        self.assertIsNone(first_reply["reply_to_id"])
        linked = self.request("POST", f"/api/practices/{parent_id}/replies", {"body": body, "reply_to_id": first_reply["id"]}, cookie)
        self.assertEqual(linked[0], 201)
        self.assertEqual(linked[1]["item"]["reply_to_id"], first_reply["id"])
        self.assertEqual(linked[1]["item"]["permalink"], f"/#/practices/{parent_id}?reply={linked[1]['item']['id']}")
        child = self.request("POST", "/api/practices", {"body": body, "parent_practice_id": parent_id}, cookie)
        self.assertEqual(child[0], 201)
        child_item = child[1]["item"]
        self.assertEqual(child_item["parent_practice_id"], parent_id)
        self.assertEqual(child_item["parent_permalink"], original["item"]["permalink"])
        self.assertEqual(self.request("GET", f"/api/practices/{parent_id}")[1]["replies"], [first_reply, linked[1]["item"]])
        detail = self.request("GET", f"/api/practices/{parent_id}")[1]
        self.assertEqual(detail["child_practices"][0]["id"], child_item["id"])
        self.assertIn(child_item["id"], [item["id"] for item in self.request("GET", "/api/practices")[1]["items"]])

    def test_public_context_is_signed_out_retrievable_and_tombstones_hide_content(self):
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "context-author", 3600)
        parent_body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "Parent."}]}]}}
        _, parent = self.request("POST", "/api/practices", {"body": parent_body}, cookie)
        parent_id = parent["item"]["id"]
        body = {"root": {"children": [
            {"type": "paragraph", "children": [
                {"type": "text", "text": "Use https://example.test/tool?q=1"},
                {"type": "link", "url": "https://example.test/docs", "children": [{"type": "text", "text": "docs"}]},
            ]},
            {"type": "image", "src": "https://example.test/diagram.png", "altText": "diagram"},
        ]}}
        _, child = self.request("POST", "/api/practices", {"body": body, "parent_practice_id": parent_id}, cookie)
        practice_id = child["item"]["id"]

        status, context = self.request("GET", f"/api/practices/{practice_id}/context")
        self.assertEqual(status, 200)
        self.assertIn("Use https://example.test/tool?q=1", context["text"])
        self.assertEqual(context["author"], child["item"]["author"])
        self.assertEqual(context["published_at"], child["item"]["published_at"])
        self.assertEqual(context["updated_at"], child["item"]["updated_at"])
        self.assertEqual(context["permalink"], self.base + child["item"]["permalink"])
        self.assertEqual(context["parent_permalink"], self.base + parent["item"]["permalink"])
        self.assertCountEqual(context["source_urls"], ["https://example.test/tool?q=1", "https://example.test/docs"])
        self.assertEqual(context["image_references"], ["https://example.test/diagram.png"])
        self.assertEqual(context["links"]["discussion"], self.base + f"/api/practices/{practice_id}/replies")
        self.assertEqual(context["links"]["parent_context"], self.base + f"/api/practices/{parent_id}/context")
        self.assertEqual(self.request("GET", context["links"]["discussion"].removeprefix(self.base))[0], 200)

        self.assertEqual(self.request("DELETE", f"/api/practices/{practice_id}", cookie=cookie)[0], 204)
        status, tombstone = self.request("GET", f"/api/practices/{practice_id}/context")
        self.assertEqual(status, 200)
        self.assertTrue(tombstone["deleted"])
        self.assertEqual(tombstone["text"], "")
        self.assertEqual(tombstone["source_urls"], [])
        self.assertEqual(tombstone["image_references"], [])
        self.assertNotIn("diagram.png", json.dumps(tombstone))
        self.assertNotIn("Use https", json.dumps(tombstone))

    def test_explicit_artifact_subject_is_durable_in_public_context_and_survives_removal(self):
        from server import google_login
        from server.db import get_db
        profile_id = "71717171-7171-4171-8171-717171717171"
        artifact_id = "81818181-8181-4181-8181-818181818181"
        conn = get_db()
        try:
            conn.execute("INSERT INTO profiles(id, google_subject, display_name) VALUES (?, 'subject-author', 'Ada')", (profile_id,))
            conn.execute("INSERT INTO artifacts(id, profile_id, category, title, slug) VALUES (?, ?, 'skill', 'Review a patch', 'review-a-patch')", (artifact_id, profile_id))
            conn.commit()
        finally:
            conn.close()
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "subject-author", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "My experience."}]}]}}
        status, published = self.request("POST", "/api/practices", {"body": body, "subject_artifact_id": artifact_id}, cookie)
        self.assertEqual(status, 201, published)
        practice_id = published["item"]["id"]
        self.assertEqual(published["item"]["subject"], {"id": artifact_id, "title": "Review a patch", "permalink": f"/artifacts/{artifact_id}", "removed": False, "category": "skill"})
        _, context = self.request("GET", f"/api/practices/{practice_id}/context")
        self.assertEqual(context["subject"], {**published["item"]["subject"], "permalink": self.base + f"/artifacts/{artifact_id}"})

        conn = get_db()
        try:
            conn.execute("UPDATE artifacts SET title='Review a patch carefully', slug='review-a-patch-carefully' WHERE id=?", (artifact_id,))
            conn.execute("UPDATE artifacts SET deleted_at='2026-12-07T12:00:00Z', instructions='', description='' WHERE id=?", (artifact_id,))
            conn.commit()
        finally:
            conn.close()
        _, context = self.request("GET", f"/api/practices/{practice_id}/context")
        self.assertEqual(context["subject"], {"id": artifact_id, "title": "Review a patch carefully", "permalink": self.base + f"/artifacts/{artifact_id}", "removed": True, "category": "skill"})
        self.assertEqual(self.request("POST", "/api/practices", {"body": body, "subject_artifact_id": "91919191-9191-4191-8191-919191919191"}, cookie)[0], 400)

    def test_reply_target_must_belong_to_discussion(self):
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "discussion-author", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "A."}]}]}}
        _, original = self.request("POST", "/api/practices", {"body": body}, cookie)
        status, result = self.request("POST", f"/api/practices/{original['item']['id']}/replies", {"body": body, "reply_to_id": "00000000-0000-0000-0000-000000000000"}, cookie)
        self.assertEqual(status, 400)
        self.assertIn("Comment not found in this discussion", result["error"])

    def test_read_write_bot_can_reply_but_read_only_bot_cannot(self):
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "bot-replier", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "A."}]}]}}
        _, original = self.request("POST", "/api/practices", {"body": body}, cookie)
        _, readonly = self.request("POST", "/api/tokens", {"tier": "read-only"}, cookie)
        self.assertEqual(self.request("POST", f"/api/practices/{original['item']['id']}/replies", {"body": body}, bearer=readonly["token"])[0], 403)
        _, readwrite = self.request("POST", "/api/tokens", {"tier": "read-write"}, cookie)
        self.assertEqual(self.request("POST", f"/api/practices/{original['item']['id']}/replies", {"body": body}, bearer=readwrite["token"])[0], 201)
        changed = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "Edited by sibling bot."}]}]}}
        self.assertEqual(self.request("PATCH", f"/api/practices/{original['item']['id']}", {"body": changed}, bearer=readwrite["token"])[0], 200)
        self.assertEqual(self.request("DELETE", f"/api/practices/{original['item']['id']}", bearer=readwrite["token"])[0], 204)

    def test_bearer_viewer_reactions_stay_on_original_profile_across_grouped_reads(self):
        from server import google_login
        from server.db import get_db
        from server.groups import link_profiles
        owner_cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "scope-owner", 3600)
        linked_cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "scope-linked", 3600)
        author_cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "scope-author", 3600)
        _, token = self.request("POST", "/api/tokens", {"tier": "read-only", "userScope": "all", "contentScope": "all"}, owner_cookie)
        content = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "Viewer scope."}]}]}}
        _, created = self.request("POST", "/api/practices", {"body": content}, author_cookie)
        practice_id = created["item"]["id"]
        _, reply = self.request("POST", f"/api/practices/{practice_id}/replies", {"body": content}, author_cookie)
        reply_id = reply["item"]["id"]
        self.assertEqual(self.request("POST", f"/api/practices/{practice_id}/like", cookie=linked_cookie)[0], 200)
        self.assertEqual(self.request("POST", f"/api/practices/{practice_id}/use", cookie=linked_cookie)[0], 200)
        self.assertEqual(self.request("POST", f"/api/replies/{reply_id}/like", cookie=linked_cookie)[0], 200)

        conn = get_db()
        owner_id = conn.execute("SELECT id FROM profiles WHERE google_subject='scope-owner'").fetchone()[0]
        linked_id = conn.execute("SELECT id FROM profiles WHERE google_subject='scope-linked'").fetchone()[0]
        link_profiles(conn, owner_id, linked_id)
        conn.commit(); conn.close()

        def assert_scope(bearer, expected, cookie=None):
            checks = []
            checks.append(self.request("GET", "/api/practices", bearer=bearer, cookie=cookie)[1]["items"])
            checks.append([self.request("GET", f"/api/practices/{practice_id}", bearer=bearer, cookie=cookie)[1]["item"]])
            checks.append(self.request("GET", f"/api/practices/{practice_id}/replies", bearer=bearer, cookie=cookie)[1]["items"])
            checks.append(self.request("GET", f"/api/profile/{owner_id}/used", bearer=bearer, cookie=cookie)[1]["items"])
            checks.append(self.request("GET", f"/api/profile/{owner_id}/practices", bearer=bearer, cookie=cookie)[1]["items"])
            activity = self.request("GET", f"/api/profile/{owner_id}/activity", bearer=bearer, cookie=cookie)[1]["items"]
            checks.append([event["item"] for event in activity if event["type"] == "practice"])
            checks.append([event["item"] for event in activity if event["type"] == "use"])
            practice_items = [item for collection in checks for item in collection if item["id"] == practice_id]
            self.assertTrue(practice_items)
            self.assertTrue(all(item["liked_by_me"] is expected for item in practice_items))
            self.assertTrue(all(item["used_by_me"] is expected for item in practice_items))
            reply_items = checks[2]
            self.assertEqual(reply_items[0]["liked_by_me"], expected)

        assert_scope(token["token"], False)
        assert_scope(None, True, owner_cookie)

    def test_bot_attribution_is_live_and_human_owner_is_credited_as_editor(self):
        from server import google_login
        from server.db import get_db
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "attribution-owner", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "Bot authored."}]}]}}
        _, token = self.request("POST", "/api/tokens", {"tier": "read-write"}, cookie)
        status, created = self.request("POST", "/api/practices", {"body": body}, bearer=token["token"])
        self.assertEqual(status, 201, created)
        item = created["item"]
        self.assertEqual(item["author"]["type"], "bot")
        self.assertTrue(item["author"]["is_bot"])
        self.assertEqual(item["author"]["owner"]["id"], item["author"]["id"])
        self.assertIn("/profile/", item["author"]["owner"]["profile_url"])
        conn = get_db()
        conn.execute("UPDATE bots SET name='Current robot', picture_url='https://example.test/bot.png' WHERE id=?", (item["author"]["bot_id"],))
        conn.commit(); conn.close()
        latest = self.request("GET", f"/api/practices/{item['id']}")[1]["item"]
        self.assertEqual(latest["author"]["display_name"], "Current robot")
        self.assertEqual(latest["author"]["picture_url"], "https://example.test/bot.png")
        changed = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "Owner edited."}]}]}}
        status, edited = self.request("PATCH", f"/api/practices/{item['id']}", {"body": changed}, cookie)
        self.assertEqual(status, 200, edited)
        self.assertEqual(edited["item"]["author"]["type"], "bot")
        self.assertEqual(edited["item"]["editor"]["type"], "human")
        self.assertEqual(edited["item"]["editor"]["id"], item["author"]["id"])
        self.assertEqual(edited["item"]["editor"]["display_name"], item["author"]["owner"]["display_name"])
        _, bot_reply = self.request("POST", f"/api/practices/{item['id']}/replies", {"body": body}, bearer=token["token"])
        reply_id = bot_reply["item"]["id"]
        self.assertEqual(bot_reply["item"]["author"]["type"], "bot")
        status, reply_edit = self.request("PATCH", f"/api/practices/{item['id']}/replies/{reply_id}", {"body": changed}, cookie)
        self.assertEqual(status, 200, reply_edit)
        detail = self.request("GET", f"/api/practices/{item['id']}")[1]
        self.assertEqual(detail["replies"][0]["editor"]["type"], "human")

    def test_read_write_bot_can_manage_listings_and_reactions_share_profile_count(self):
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "listing-bot-owner", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "Like me."}]}]}}
        _, token = self.request("POST", "/api/tokens", {"tier": "read-write"}, cookie)
        _, practice = self.request("POST", "/api/practices", {"body": body}, bearer=token["token"])
        self.assertEqual(self.request("POST", f"/api/practices/{practice['item']['id']}/like", bearer=token["token"])[1]["count"], 1)
        self.assertEqual(self.request("POST", f"/api/practices/{practice['item']['id']}/like", cookie=cookie)[1]["count"], 1)
        with patch("server.listings._github_json", return_value=[]):
            status, listed = self.request("POST", "/api/listings", {"category": "skill", "sourceUrl": "https://github.com/owner/skill"}, bearer=token["token"])
        self.assertEqual(status, 201, listed)
        self.assertEqual(listed["item"]["author"]["type"], "bot")
        listing_id = listed["item"]["id"]
        self.assertEqual(self.request("GET", f"/api/profile/{practice['item']['author']['id']}/listings?category=skill")[1]["items"][0]["author"]["display_name"], listed["item"]["author"]["display_name"])
        self.assertEqual(self.request("DELETE", f"/api/listings/{listing_id}", bearer=token["token"])[0], 200)

    def test_owners_can_edit_old_practices_and_comments(self):
        from server import google_login
        from server.db import get_db
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "edit-owner", 3600)
        other_cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "other-owner", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "Original."}]}]}}
        changed = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "Corrected."}]}]}}
        _, result = self.request("POST", "/api/practices", {"body": body}, cookie)
        practice_id = result["item"]["id"]
        self.assertEqual(self.request("PATCH", f"/api/practices/{practice_id}", {"body": changed}, other_cookie)[0], 404)
        status, edited = self.request("PATCH", f"/api/practices/{practice_id}", {"body": changed}, cookie)
        self.assertEqual(status, 200)
        self.assertEqual(edited["item"]["published_at"], result["item"]["published_at"])
        self.assertEqual(edited["item"]["body"]["root"]["children"][0]["children"][0]["text"], "Corrected.")
        _, reply = self.request("POST", f"/api/practices/{practice_id}/replies", {"body": body}, cookie)
        self.assertEqual(self.request("PATCH", f"/api/practices/{practice_id}/replies/{reply['item']['id']}", {"body": changed}, cookie)[0], 200)
        conn = get_db()
        conn.execute("UPDATE practices SET published_at='2000-01-01T00:00:00.000Z' WHERE id=?", (practice_id,))
        reply_id = reply["item"]["id"]
        conn.execute("UPDATE practice_replies SET published_at='2000-01-01T00:00:00.000Z' WHERE id=?", (reply_id,))
        conn.commit(); conn.close()
        _, actions = self.request("GET", f"/api/practices/{practice_id}?actions=1", cookie=cookie)
        self.assertTrue(actions["item"]["viewer_can_edit"])
        self.assertIsNone(actions["item"]["edit_until"])
        self.assertTrue(actions["item"]["viewer_can_delete"])
        for path in (f"/api/practices/{practice_id}", f"/api/practices/{practice_id}/replies/{reply_id}"):
            status, edited = self.request("PATCH", path, {"body": changed}, cookie)
            self.assertEqual(status, 200)
            self.assertIsNone(edited["item"]["edit_until"])
            self.assertEqual(edited["item"]["published_at"], "2000-01-01T00:00:00.000Z")
        self.assertEqual(self.request("PATCH", f"/api/practices/{reply['item']['practice_id']}/replies/{reply['item']['id']}", {"body": {}}, other_cookie)[0], 404)

    def test_delete_tombstones_practice_and_reply_without_losing_discussion_anchors(self):
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "delete-owner", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "Secret text and image"}]}]}}
        _, root = self.request("POST", "/api/practices", {"body": body}, cookie)
        pid = root["item"]["id"]
        _, first = self.request("POST", f"/api/practices/{pid}/replies", {"body": body}, cookie)
        _, second = self.request("POST", f"/api/practices/{pid}/replies", {"body": body, "reply_to_id": first["item"]["id"]}, cookie)
        self.assertEqual(self.request("DELETE", f"/api/practices/{pid}/replies/{first['item']['id']}", cookie=cookie)[0], 204)
        self.assertEqual(self.request("DELETE", f"/api/practices/{pid}", cookie=cookie)[0], 204)
        status, detail = self.request("GET", f"/api/practices/{pid}")
        self.assertEqual(status, 200)
        self.assertTrue(detail["item"]["deleted"])
        self.assertNotIn("Secret", json.dumps(detail["item"]))
        self.assertEqual([r["id"] for r in detail["replies"]], [first["item"]["id"], second["item"]["id"]])
        self.assertTrue(detail["replies"][0]["deleted"])
        self.assertEqual(detail["replies"][1]["reply_to_id"], first["item"]["id"])
        self.assertNotIn(pid, [item["id"] for item in self.request("GET", "/api/practices")[1]["items"]])

    def test_likes_and_use_are_independent_reversible_and_publicly_listed(self):
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "reaction-reader", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "Useful practice."}]}]}}
        _, original = self.request("POST", "/api/practices", {"body": body}, cookie)
        item = original["item"]
        practice_id = item["id"]
        profile_id = item["author"]["id"]

        # INSERT OR IGNORE makes repeated set requests idempotent.
        self.assertEqual(self.request("POST", f"/api/practices/{practice_id}/like", cookie=cookie)[1]["count"], 1)
        self.assertEqual(self.request("POST", f"/api/practices/{practice_id}/like", cookie=cookie)[1]["count"], 1)
        _, token = self.request("POST", "/api/tokens", {"tier": "read-write"}, cookie)
        used = self.request("POST", f"/api/practices/{practice_id}/use", bearer=token["token"])
        self.assertEqual(used[0], 200)
        self.assertTrue(used[1]["active"])
        self.assertIsNotNone(used[1]["created_at"])

        detail = self.request("GET", f"/api/practices/{practice_id}", cookie=cookie)[1]
        self.assertEqual(detail["item"]["like_count"], 1)
        self.assertTrue(detail["item"]["liked_by_me"])
        self.assertEqual(detail["item"]["use_count"], 1)
        self.assertTrue(detail["item"]["used_by_me"])
        used_collection = self.request("GET", f"/api/profile/{profile_id}/used")[1]["items"]
        self.assertEqual([record["id"] for record in used_collection], [practice_id])
        self.assertEqual(used_collection[0]["used_at"], used[1]["created_at"])

        _, reply = self.request("POST", f"/api/practices/{practice_id}/replies", {"body": body}, cookie)
        reply_id = reply["item"]["id"]
        self.assertEqual(self.request("POST", f"/api/replies/{reply_id}/like", cookie=cookie)[1]["count"], 1)
        replies = self.request("GET", f"/api/practices/{practice_id}/replies", cookie=cookie)[1]["items"]
        self.assertEqual(replies[0]["like_count"], 1)
        self.assertTrue(replies[0]["liked_by_me"])

        self.assertEqual(self.request("DELETE", f"/api/practices/{practice_id}/like", cookie=cookie)[1]["count"], 0)
        self.assertEqual(self.request("DELETE", f"/api/practices/{practice_id}/use", bearer=token["token"])[1]["count"], 0)
        home_item = next(x for x in self.request("GET", "/api/practices", cookie=cookie)[1]["items"] if x["id"] == practice_id)
        self.assertEqual(home_item["like_count"], 0)
        self.assertFalse(home_item["liked_by_me"])
        self.assertEqual(home_item["use_count"], 0)
        self.assertFalse(home_item["used_by_me"])
        self.assertEqual(self.request("GET", f"/api/profile/{profile_id}/used")[1]["items"], [])

    def test_use_is_practice_only_and_reactions_require_writer_access(self):
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "reaction-owner", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "A."}]}]}}
        _, original = self.request("POST", "/api/practices", {"body": body}, cookie)
        _, reply = self.request("POST", f"/api/practices/{original['item']['id']}/replies", {"body": body}, cookie)
        self.assertEqual(self.request("POST", f"/api/replies/{reply['item']['id']}/use", cookie=cookie)[0], 404)
        _, readonly = self.request("POST", "/api/tokens", {"tier": "read-only"}, cookie)
        self.assertEqual(self.request("POST", f"/api/practices/{original['item']['id']}/like", bearer=readonly["token"])[0], 403)
        self.assertEqual(self.request("POST", f"/api/practices/{original['item']['id']}/like", cookie=cookie,
                                       auth_header="bEaReR invalid")[0], 401)
        self.assertEqual(self.request("POST", f"/api/practices/{original['item']['id']}/like", cookie=cookie,
                                       auth_header="Basic invalid")[0], 401)


if __name__ == "__main__":
    unittest.main()
