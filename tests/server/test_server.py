import importlib
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest.mock import patch


class MinimalServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.dist_dir = Path(cls.temp_dir.name) / "dist"
        cls.dist_dir.mkdir()
        (cls.dist_dir / "index.html").write_text("<h1>Open Practices</h1>")
        (cls.dist_dir / "main.js").write_text("ok")
        # A legacy database is intentionally present and must never be read.
        legacy = Path(cls.temp_dir.name) / "legacy.sqlite"
        legacy.write_bytes(b"not a database")
        os.environ["SQLITE_DB_PATH"] = str(legacy)
        os.environ["OPEN_PRACTICES_DB"] = str(Path(cls.temp_dir.name) / "open-practices.sqlite")
        os.environ["APP_DIST_DIR"] = str(cls.dist_dir)
        import server.server as module
        cls.module = importlib.reload(module)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), cls.module.Handler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.thread.join()
        cls.httpd.server_close()
        cls.temp_dir.cleanup()
        os.environ.pop("SQLITE_DB_PATH", None)
        os.environ.pop("OPEN_PRACTICES_DB", None)
        os.environ.pop("APP_DIST_DIR", None)

    def get(self, path, headers=None):
        request = urllib.request.Request(self.base + path, headers=headers or {})
        with urllib.request.urlopen(request) as response:
            return response.status, response.headers, response.read()

    def test_empty_feed_and_retired_api_boundary(self):
        status, _, body = self.get("/api/practices")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"items": [], "has_more": False})
        for path in ("/api/practices/22222222-2222-2222-2222-222222222222", "/api/tools", "/api/hashtags?q=x", "/rest/v1/practices"):
            with self.subTest(path=path), self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(self.base + path)
            self.assertEqual(error.exception.code, 404)

    def test_public_profile_collections_and_activity_endpoint(self):
        from server.db import get_db
        conn = get_db()
        try:
            conn.execute("INSERT INTO profiles(id, google_subject, display_name) VALUES ('profile-activity', 'activity-subject', 'Ada')")
            conn.execute("INSERT INTO profiles(id, google_subject, display_name) VALUES ('profile-author', 'author-subject', 'Grace')")
            conn.execute("INSERT INTO practices(id, author_profile_id, body, published_at, updated_at) VALUES ('practice-own', 'profile-activity', '{\"root\":{\"type\":\"root\",\"version\":1,\"children\":[]}}', '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')")
            conn.execute("INSERT INTO practices(id, author_profile_id, body, published_at, updated_at) VALUES ('practice-used', 'profile-author', '{\"root\":{\"type\":\"root\",\"version\":1,\"children\":[]}}', '2026-11-30T00:00:00Z', '2026-11-30T00:00:00Z')")
            conn.execute("INSERT INTO practice_replies(id, practice_id, author_profile_id, body, published_at, updated_at) VALUES ('reply-own', 'practice-used', 'profile-activity', '{\"root\":{\"type\":\"root\",\"version\":1,\"children\":[]}}', '2026-12-02T00:00:00Z', '2026-12-02T00:00:00Z')")
            conn.execute("INSERT INTO github_listings(id, profile_id, category, name, source_url, github_owner, github_repo, created_at) VALUES ('listing-own', 'profile-activity', 'skill', 'Listed skill', 'https://github.com/ada/skill', 'ada', 'skill', '2026-12-03T00:00:00Z')")
            conn.execute("INSERT INTO practice_reactions(profile_id, target_type, target_id, reaction, created_at) VALUES ('profile-activity', 'practice', 'practice-used', 'use', '2026-12-04T00:00:00Z')")
            conn.commit()
        finally:
            conn.close()

        status, _, body = self.get('/api/profile/profile-activity/activity')
        self.assertEqual(status, 200)
        activity = json.loads(body)['items']
        self.assertEqual([item['type'] for item in activity], ['use', 'listing', 'practice'])
        self.assertEqual(activity[0]['item']['author']['id'], 'profile-author')
        self.assertEqual(activity[0]['item']['used_at'], '2026-12-04T00:00:00Z')
        self.assertEqual(activity[2]['item']['id'], 'practice-own')

        status, _, body = self.get('/api/profile/profile-activity/practices')
        self.assertEqual(status, 200)
        self.assertEqual([item['id'] for item in json.loads(body)['items']], ['practice-own'])
        status, _, body = self.get('/api/profile/profile-activity/listings?category=skill')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)['items'][0]['id'], 'listing-own')

        conn = get_db()
        try:
            conn.execute("DELETE FROM practice_reactions WHERE profile_id='profile-activity' AND reaction='use'")
            conn.commit()
        finally:
            conn.close()
        status, _, body = self.get('/api/profile/profile-activity/activity')
        self.assertEqual(status, 200)
        self.assertEqual([item['type'] for item in json.loads(body)['items']], ['listing', 'practice'])

    def test_artifact_collection_detail_and_permalink_are_public_http_pages(self):
        from server.db import get_db
        conn = get_db()
        try:
            conn.execute("INSERT INTO profiles(id, google_subject, display_name) VALUES ('22222222-2222-4222-8222-222222222222', 'artifact-owner', 'Ada')")
            conn.execute("INSERT INTO github_listings(id, profile_id, category, name, source_url, github_owner, github_repo, github_folder, github_ref, created_at) VALUES ('33333333-3333-4333-8333-333333333333', '22222222-2222-4222-8222-222222222222', 'skill', 'Review a patch', 'https://github.com/ada/skills/tree/main/review', 'ada', 'skills', 'review', 'main', '2026-12-01T00:00:00Z')")
            conn.commit()
        finally:
            conn.close()

        collection_status, collection_headers, collection_body = self.get('/u/22222222-2222-4222-8222-222222222222/skills')
        self.assertEqual(collection_status, 200)
        self.assertIn('text/html', collection_headers['Content-Type'])
        self.assertIn('Accept', collection_headers['Vary'])
        self.assertIn(b'Review a patch', collection_body)
        self.assertIn(b'/u/22222222-2222-4222-8222-222222222222/skills/review-a-patch', collection_body)

        detail_status, _, detail_body = self.get('/u/22222222-2222-4222-8222-222222222222/skills/review-a-patch')
        self.assertEqual(detail_status, 200)
        self.assertIn('Accept', self.get(f'/u/22222222-2222-4222-8222-222222222222/skills/review-a-patch')[1]['Vary'])
        self.assertIn(b'Copy link', detail_body)
        self.assertIn(b'/artifacts/33333333-3333-4333-8333-333333333333', detail_body)
        permalink_status, _, permalink_body = self.get('/artifacts/33333333-3333-4333-8333-333333333333')
        self.assertEqual(permalink_status, 200)
        self.assertIn(b'Review a patch', permalink_body)

    def test_artifact_http_negotiates_markdown_and_downloads_apm_skill(self):
        from server.db import get_db
        profile = '12121212-1212-4212-8212-121212121212'
        skill = '13131313-1313-4313-8313-131313131313'
        bundle = '14141414-1414-4414-8414-141414141414'
        legacy = '15151515-1515-4515-8515-151515151515'
        body = {"root": {"type": "root", "version": 1, "children": [
            {"type": "heading", "tag": "h1", "children": [{"type": "text", "text": "Review"}]},
            {"type": "paragraph", "children": [{"type": "text", "text": "Use ", "format": 0}, {"type": "text", "text": "carefully", "format": 1}, {"type": "text", "text": " and ", "format": 0}, {"type": "link", "url": "https://example.test/a?q=1", "children": [{"type": "text", "text": "read docs"}]}]},
            {"type": "list", "listType": "bullet", "children": [{"type": "listitem", "children": [{"type": "text", "text": "Check tests"}]}]},
            {"type": "code", "children": [{"type": "text", "text": "git diff"}]}
        ]}}
        conn = get_db()
        try:
            conn.execute("INSERT INTO profiles(id, google_subject, display_name) VALUES (?, 'markdown-owner', 'Ada')", (profile,))
            conn.execute("INSERT INTO artifacts(id, profile_id, category, title, slug, description, instructions) VALUES (?, ?, 'skill', ?, 'review-a-patch', ?, ?)", (skill, profile, 'Review a patch', 'Review: "carefully"', json.dumps(body)))
            conn.execute("INSERT INTO artifacts(id, profile_id, category, title, slug, instructions) VALUES (?, ?, 'bundle', 'Create a bundle', 'create-a-bundle', ?)", (bundle, profile, json.dumps(body)))
            conn.execute("INSERT INTO github_listings(id, profile_id, category, name, source_url, github_owner, github_repo, github_folder, github_ref) VALUES (?, ?, 'skill', 'Legacy source', 'https://github.com/ada/tools/tree/release/skills/review', 'ada', 'tools', 'skills/review', 'release')", (legacy, profile))
            from server.db import initialize_schema
            initialize_schema(conn)
            conn.commit()
        finally:
            conn.close()

        markdown = {'Accept': 'text/markdown'}
        status, headers, content = self.get(f'/u/{profile}/skills/review-a-patch', markdown)
        self.assertEqual(status, 200)
        self.assertIn('text/markdown', headers['Content-Type'])
        self.assertIn('Accept', headers['Vary'])
        frontmatter, instructions = content.decode().split('---\n', 2)[1:]
        metadata = {}
        for line in frontmatter.splitlines():
            key, value = line.split(': ', 1)
            metadata[key] = json.loads(value) if value.startswith('"') else value
        self.assertEqual(metadata, {'name': 'review-a-patch', 'description': 'Review: "carefully"'})
        self.assertIn('# Review', instructions)
        self.assertIn('**carefully**', instructions)
        self.assertIn('[read docs](https://example.test/a?q=1)', instructions)
        self.assertIn('- Check tests', instructions)
        self.assertIn('```', instructions)

        status, headers, content = self.get(f'/artifacts/{skill}', {'Accept': 'text/markdown'})
        self.assertEqual(status, 200)
        self.assertTrue(content.startswith(b'---\n'))
        status, _, content = self.get(f'/u/{profile}/bundles', {'Accept': 'text/markdown'})
        self.assertEqual(status, 200)
        self.assertIn(b'/artifacts/' + bundle.encode(), content)
        status, headers, content = self.get(f'/artifacts/{bundle}', {'Accept': 'text/markdown'})
        self.assertEqual(status, 200)
        self.assertIn(b'# Review', content)
        status, headers, content = self.get(f'/artifacts/{legacy}', {'Accept': 'text/markdown'})
        self.assertEqual(status, 200)
        self.assertTrue(content.decode().startswith('Use this exact GitHub source for the current version: https://github.com/ada/tools/tree/release/skills/review'))
        status, headers, content = self.get(f'/artifacts/{skill}?download=1')
        self.assertEqual(status, 200)
        self.assertIn('attachment; filename="SKILL.md"', headers.get('Content-Disposition', ''))
        self.assertTrue(content.startswith(b'---\n'))

    def test_artifact_collections_resolve_verified_aliases_and_merged_slug_collisions(self):
        from server.db import get_db
        first = '66666666-6666-4666-8666-666666666666'
        second = '77777777-7777-4777-8777-777777777777'
        conn = get_db()
        try:
            conn.execute("INSERT INTO profiles(id, google_subject, display_name) VALUES (?, 'artifact-alias-one', 'Ada')", (first,))
            conn.execute("INSERT INTO profiles(id, google_subject, display_name) VALUES (?, 'artifact-alias-two', 'Grace')", (second,))
            conn.execute("INSERT INTO github_account_claims(profile_id, github_user_id, github_login) VALUES (?, '51', 'ada')", (first,))
            conn.execute("INSERT INTO github_account_claims(profile_id, github_user_id, github_login) VALUES (?, '52', 'grace')", (second,))
            for artifact_id, owner, title, created in (
                ('88888888-8888-4888-8888-888888888888', first, 'Review a patch', '2026-12-01T00:00:00Z'),
                ('99999999-9999-4999-8999-999999999999', second, 'Review a patch', '2026-12-02T00:00:00Z'),
            ):
                conn.execute("INSERT INTO artifacts(id, profile_id, category, title, slug, created_at) VALUES (?, ?, 'skill', ?, 'review-a-patch', ?)", (artifact_id, owner, title, created))
            conn.execute("INSERT INTO artifacts(id, profile_id, category, title, slug) VALUES ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', ?, 'bundle', 'Review a patch', 'review-a-patch')", (second,))
            from server.groups import link_profiles
            link_profiles(conn, first, second)
            conn.commit()
        finally:
            conn.close()

        for alias in ('ada', 'grace', first):
            status, _, body = self.get(f'/u/{alias}/skills')
            self.assertEqual(status, 200)
            self.assertIn(b'Review a patch', body)
        status, _, body = self.get(f'/u/grace/skills/review-a-patch-2')
        self.assertEqual(status, 200)
        self.assertIn(b'/artifacts/99999999-9999-4999-8999-999999999999', body)
        permalink_status, _, permalink_body = self.get('/artifacts/99999999-9999-4999-8999-999999999999')
        self.assertEqual(permalink_status, 200)
        self.assertIn(b'/u/ada/skills/review-a-patch-2', permalink_body)
        bundle_status, _, bundle_body = self.get('/u/grace/bundles/review-a-patch')
        self.assertEqual(bundle_status, 200)
        self.assertIn(b'/artifacts/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', bundle_body)

        from server.groups import choose_primary
        conn = get_db()
        try:
            choose_primary(conn, first, second)
            conn.commit()
        finally:
            conn.close()
        primary_status, _, primary_body = self.get('/u/ada/skills')
        self.assertEqual(primary_status, 200)
        self.assertIn(b'/u/grace/skills/review-a-patch-2', primary_body)

        conn = get_db()
        try:
            conn.execute("DELETE FROM github_account_claims WHERE profile_id=?", (second,))
            conn.commit()
        finally:
            conn.close()
        uuid_status, _, uuid_body = self.get(f'/u/{second}/skills')
        self.assertEqual(uuid_status, 200)
        self.assertIn(b'Review a patch', uuid_body)
        from server.groups import unlink_profile
        conn = get_db()
        try:
            unlink_profile(conn, second, first)
            conn.commit()
        finally:
            conn.close()
        unlinked_status, _, unlinked_body = self.get(f'/u/{second}/skills')
        self.assertEqual(unlinked_status, 200)
        self.assertIn(b'/artifacts/99999999-9999-4999-8999-999999999999', unlinked_body)
        self.assertNotIn(b'/artifacts/88888888-8888-4888-8888-888888888888', unlinked_body)

    def test_session_status_signout_and_retired_writes(self):
        from server import google_login
        with patch.dict(os.environ, GOOGLE_CLIENT_ID="client", GOOGLE_CLIENT_SECRET="secret"):
            _, headers, body = self.get("/auth/session")
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertEqual(json.loads(body), {"signedIn": False, "loginAvailable": True, "displayName": None})
            token = google_login.sign(google_login.SESSION, "google-subject", 60)
            request = urllib.request.Request(self.base + "/auth/session", headers={"Cookie": google_login.SESSION + "=" + token})
            with urllib.request.urlopen(request) as response:
                self.assertEqual(json.load(response)["signedIn"], True)
            request = urllib.request.Request(self.base + "/api/practices", data=b'{"body":"retired"}', method="POST")
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(request)
            self.assertEqual(error.exception.code, 403)
            import http.client
            client = http.client.HTTPConnection("127.0.0.1", self.httpd.server_port)
            try:
                client.request("POST", "/auth/logout", headers={"Origin": "null", "Sec-Fetch-Site": "same-origin", "Cookie": google_login.SESSION + "=" + token})
                response = client.getresponse()
                self.assertEqual(response.status, 303)
                self.assertEqual(response.getheader("Location"), "/")
                self.assertTrue(any(google_login.SESSION in item for item in response.msg.get_all("Set-Cookie")))
            finally:
                client.close()

    def test_simulated_google_flow_over_http(self):
        from server import google_login
        from urllib.parse import parse_qs, urlsplit
        import http.client

        with patch.dict(os.environ, GOOGLE_CLIENT_ID="client", GOOGLE_CLIENT_SECRET="secret"):
            client = http.client.HTTPConnection("127.0.0.1", self.httpd.server_port)
            try:
                client.request("GET", "/auth/google/start")
                start = client.getresponse()
                self.assertEqual(start.status, 303)
                authorize = urlsplit(start.getheader("Location"))
                state = parse_qs(authorize.query)["state"][0]
                flow_cookie = start.getheader("Set-Cookie").split(";", 1)[0]
                with patch.object(google_login, "google_subject", return_value="http-test-subject"):
                    client.request("GET", "/auth/google/callback?code=simulated&state=" + state, headers={"Cookie": flow_cookie})
                    callback = client.getresponse()
                    self.assertEqual(callback.status, 303)
                    self.assertEqual(callback.getheader("Location"), "/")
                    session_cookie = next(item.split(";", 1)[0] for item in callback.msg.get_all("Set-Cookie") if item.startswith(google_login.SESSION + "="))
                client.request("GET", "/auth/session", headers={"Cookie": session_cookie})
                session = client.getresponse()
                body = json.loads(session.read())
                self.assertEqual(body["signedIn"], True)
                self.assertEqual(body["loginAvailable"], True)
                self.assertTrue(body["profileId"])
                self.assertIsNone(body["displayName"])
            finally:
                client.close()

    def test_static_files_and_traversal_boundary(self):
        self.assertEqual(self.get("/")[0], 200)
        self.assertEqual(self.get("/main.js")[0], 200)
        for path in ("/%2e%2e/legacy.sqlite", "/%2e%2e%2flegacy.sqlite", "/missing.js"):
            with self.subTest(path=path), self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(self.base + path)
            self.assertEqual(error.exception.code, 404)

    def test_head_returns_no_body(self):
        request = urllib.request.Request(self.base + "/main.js", method="HEAD")
        with urllib.request.urlopen(request) as response:
            self.assertEqual(response.read(), b"")
            self.assertEqual(response.headers["Content-Length"], "2")


if __name__ == "__main__":
    unittest.main()
