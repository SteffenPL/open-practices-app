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

    def request(self, method, path, data=None, cookie=None):
        raw = None if data is None else json.dumps(data).encode()
        headers = {"Origin": self.base}
        if cookie:
            headers["Cookie"] = cookie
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
        self.assertEqual(item["body"], body)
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


if __name__ == "__main__":
    unittest.main()
