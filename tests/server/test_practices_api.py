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

    def request(self, method, path, data=None, cookie=None, bearer=None):
        raw = None if data is None else json.dumps(data).encode()
        headers = {"Origin": self.base}
        if cookie:
            headers["Cookie"] = cookie
        if bearer:
            headers["Authorization"] = "Bearer " + bearer
        if raw is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=raw, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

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

    def test_reply_target_must_belong_to_discussion(self):
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "discussion-author", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "A."}]}]}}
        _, original = self.request("POST", "/api/practices", {"body": body}, cookie)
        status, result = self.request("POST", f"/api/practices/{original['item']['id']}/replies", {"body": body, "reply_to_id": "00000000-0000-0000-0000-000000000000"}, cookie)
        self.assertEqual(status, 400)
        self.assertIn("Reply target", result["error"])

    def test_read_write_bot_can_reply_but_read_only_bot_cannot(self):
        from server import google_login
        cookie = google_login.SESSION + "=" + google_login.sign(google_login.SESSION, "bot-replier", 3600)
        body = {"root": {"children": [{"type": "paragraph", "children": [{"type": "text", "text": "A."}]}]}}
        _, original = self.request("POST", "/api/practices", {"body": body}, cookie)
        _, readonly = self.request("POST", "/api/tokens", {"tier": "read-only"}, cookie)
        self.assertEqual(self.request("POST", f"/api/practices/{original['item']['id']}/replies", {"body": body}, bearer=readonly["token"])[0], 403)
        _, readwrite = self.request("POST", "/api/tokens", {"tier": "read-write"}, cookie)
        self.assertEqual(self.request("POST", f"/api/practices/{original['item']['id']}/replies", {"body": body}, bearer=readwrite["token"])[0], 201)


if __name__ == "__main__":
    unittest.main()
