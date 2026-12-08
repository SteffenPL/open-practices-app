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
        # This endpoint is global. Use an isolated empty database so other tests
        # sharing the server process cannot make the feed nonempty.
        original_db = os.environ["OPEN_PRACTICES_DB"]
        with tempfile.TemporaryDirectory() as temp_dir:
            os.environ["OPEN_PRACTICES_DB"] = str(Path(temp_dir) / "empty.sqlite")
            try:
                status, _, body = self.get("/api/practices")
            finally:
                os.environ["OPEN_PRACTICES_DB"] = original_db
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
            conn.execute("INSERT INTO practice_replies(id, practice_id, author_profile_id, body, published_at, updated_at) VALUES ('reply-to-own', 'practice-own', 'profile-author', '{\"root\":{\"type\":\"root\",\"version\":1,\"children\":[]}}', '2026-12-02T00:00:00Z', '2026-12-02T00:00:00Z')")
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
        self.assertEqual(activity[2]['item']['reply_count'], 1)

        status, _, body = self.get('/api/profile/profile-activity/practices')
        self.assertEqual(status, 200)
        self.assertEqual([item['id'] for item in json.loads(body)['items']], ['practice-own'])
        self.assertEqual(json.loads(body)['items'][0]['reply_count'], 1)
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
        self.assertIn(b'class="artifact-collection"', collection_body)
        self.assertIn(b'class="artifact-list-entry"', collection_body)
        self.assertNotIn(b'<article>', collection_body)

        detail_status, _, detail_body = self.get('/u/22222222-2222-4222-8222-222222222222/skills/review-a-patch')
        self.assertEqual(detail_status, 200)
        self.assertIn('Accept', self.get(f'/u/22222222-2222-4222-8222-222222222222/skills/review-a-patch')[1]['Vary'])
        self.assertIn(b'Copy link', detail_body)
        self.assertIn(b'/artifacts/33333333-3333-4333-8333-333333333333', detail_body)
        self.assertIn(b'class="artifact-document"', detail_body)
        self.assertIn(b'class="artifact-actions"', detail_body)
        permalink_status, _, permalink_body = self.get('/artifacts/33333333-3333-4333-8333-333333333333')
        self.assertEqual(permalink_status, 200)
        self.assertIn(b'Review a patch', permalink_body)

    def test_artifact_practice_backlinks_show_human_bot_owner_and_editor_attribution(self):
        from server.db import get_db
        owner = '20202020-2020-4020-8020-202020202020'
        editor = '30303030-3030-4030-8030-303030303030'
        artifact = '40404040-4040-4040-8040-404040404040'
        human_practice = '50505050-5050-4050-8050-505050505050'
        bot_practice = '60606060-6060-4060-8060-606060606060'
        conn = get_db()
        try:
            conn.execute("INSERT INTO profiles(id, google_subject, display_name, picture_url) VALUES (?, 'attribution-owner', 'Ada', 'https://example.test/ada.png')", (owner,))
            conn.execute("INSERT INTO profiles(id, google_subject, display_name, picture_url) VALUES (?, 'attribution-editor', 'Grace', 'https://example.test/grace.png')", (editor,))
            conn.execute("INSERT INTO bots(id, owner_profile_id, name, picture_url, created_at) VALUES ('author-bot', ?, 'Ada Bot', 'https://example.test/ada-bot.png', '2026-12-01T00:00:00Z')", (owner,))
            conn.execute("INSERT INTO artifacts(id, profile_id, category, title, slug) VALUES (?, ?, 'skill', 'Review', 'review')", (artifact, owner))
            for practice_id, profile, actor, bot, editor_type, editor_profile, published in (
                (human_practice, owner, 'human', None, 'human', editor, '2026-12-01T00:00:00Z'),
                (bot_practice, owner, 'bot', 'author-bot', None, None, '2026-12-02T00:00:00Z'),
            ):
                body = json.dumps({"root": {"type": "root", "children": [{"type": "paragraph", "children": [{"type": "text", "text": practice_id}]}]}})
                conn.execute("INSERT INTO practices(id, author_profile_id, body, published_at, updated_at, author_actor_type, author_bot_id, editor_actor_type, editor_profile_id, subject_artifact_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (practice_id, profile, body, published, published, actor, bot, editor_type, editor_profile, artifact))
            conn.commit()
        finally:
            conn.close()

        _, _, page = self.get(f'/artifacts/{artifact}')
        human_position = page.index(f'/#/practices/{human_practice}'.encode())
        bot_position = page.index(f'/#/practices/{bot_practice}'.encode())
        self.assertLess(bot_position, human_position)
        self.assertIn(b'>Ada Bot</a>', page)
        self.assertIn(b'Bot', page)
        self.assertIn(b'https://example.test/ada-bot.png', page)
        self.assertIn(b'https://example.test/ada.png', page)
        self.assertIn(b'https://example.test/grace.png', page)
        self.assertIn(b'owned by <a href="/#/profile/' + owner.encode() + b'">Ada</a>', page)
        self.assertIn(b'edited by ', page)
        self.assertIn(b'<a href="/#/profile/' + editor.encode() + b'">Grace</a>', page)
        self.assertIn(b'>Practice</a>', page)
        self.assertIn(b'<a href="/#/profile/' + owner.encode() + b'">Ada</a>', page)

    def test_public_artifact_backlinks_group_owner_bots_first_and_keep_removed_subject_identity(self):
        from server.db import get_db
        owner = '21212121-2121-4121-8121-212121212121'
        other = '31313131-3131-4131-8131-313131313131'
        artifact = '41414141-4141-4141-8141-414141414141'
        practices = {
            '61616161-6161-4161-8161-616161616161': ('owner', 'human', None, '2026-12-01T00:00:00Z', 'Owner human oldest'),
            '71717171-7171-4171-8171-717171717171': ('owner', 'bot', 'bot-about', '2026-12-04T00:00:00Z', 'Owner bot newest'),
            '81818181-8181-4181-8181-818181818181': ('other', 'human', None, '2026-12-02T00:00:00Z', 'Other author oldest'),
            '91919191-9191-4191-8191-919191919191': ('other', 'human', None, '2026-12-05T00:00:00Z', 'Other author newest'),
        }
        conn = get_db()
        try:
            conn.execute("INSERT INTO profiles(id, google_subject, display_name) VALUES (?, 'backlink-owner', 'Ada')", (owner,))
            conn.execute("INSERT INTO profiles(id, google_subject, display_name) VALUES (?, 'backlink-other', 'Grace')", (other,))
            conn.execute("INSERT INTO bots(id, owner_profile_id, name, created_at) VALUES ('bot-about', ?, 'Ada Bot', '2026-12-01T00:00:00Z')", (owner,))
            conn.execute("INSERT INTO artifacts(id, profile_id, category, title, slug, source_url, github_owner, github_repo) VALUES (?, ?, 'skill', 'Review a patch', 'review-a-patch', 'https://github.com/ada/skills', 'ada', 'skills')", (artifact, owner))
            for practice_id, (author, actor_type, bot_id, created, summary) in practices.items():
                profile = owner if author == 'owner' else other
                body = json.dumps({"root": {"type": "root", "children": [{"type": "paragraph", "children": [{"type": "text", "text": summary}]}]}})
                conn.execute("INSERT INTO practices(id, author_profile_id, body, published_at, updated_at, author_actor_type, author_bot_id, subject_artifact_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (practice_id, profile, body, created, created, actor_type, bot_id, artifact))
            for practice_id, text in (("a1a1a1a1-a1a1-41a1-81a1-a1a1a1a1a1a1", f"Inline citation https://open-practices.exe.xyz/artifacts/{artifact}"), ("b2b2b2b2-b2b2-42b2-82b2-b2b2b2b2b2b2", "Same source https://github.com/ada/skills")):
                body = json.dumps({"root": {"type": "root", "children": [{"type": "paragraph", "children": [{"type": "text", "text": text}]}]}})
                conn.execute("INSERT INTO practices(id, author_profile_id, body, published_at, updated_at) VALUES (?, ?, ?, '2026-12-06T00:00:00Z', '2026-12-06T00:00:00Z')", (practice_id, other, body))
            conn.commit()
        finally:
            conn.close()

        _, _, html_body = self.get(f'/artifacts/{artifact}')
        owner_old, owner_bot_new, other_old, other_new = practices
        positions = [html_body.index(f'/#/practices/{practice_id}'.encode()) for practice_id in (owner_bot_new, owner_old, other_new, other_old)]
        self.assertEqual(positions, sorted(positions))
        self.assertIn(b"Original owner's Practices", html_body)
        self.assertIn(b'Other authors', html_body)
        self.assertIn(b'Owner bot newest', html_body)
        self.assertIn(b'Write a Practice about this', html_body)
        self.assertNotIn(b'a1a1a1a1-a1a1-41a1-81a1-a1a1a1a1a1a1', html_body)
        self.assertNotIn(b'b2b2b2b2-b2b2-42b2-82b2-b2b2b2b2b2b2', html_body)
        _, _, markdown = self.get(f'/artifacts/{artifact}', {'Accept': 'text/markdown'})
        self.assertNotIn(b'Practices about this', markdown)

        conn = get_db()
        try:
            conn.execute("UPDATE artifacts SET title='Review a patch carefully', slug='review-a-patch-carefully' WHERE id=?", (artifact,))
            conn.commit()
        finally:
            conn.close()
        _, _, renamed = self.get(f'/api/practices/{owner_bot_new}/context')
        self.assertIn(b'Review a patch carefully', renamed)
        self.assertIn(b'"id":"' + artifact.encode() + b'"', renamed)

        conn = get_db()
        try:
            conn.execute("UPDATE artifacts SET deleted_at='2026-12-07T00:00:00Z', slug='!deleted-' || id WHERE id=?", (artifact,))
            replacement = '51515151-5151-4151-8151-515151515151'
            conn.execute("INSERT INTO artifacts(id, profile_id, category, title, slug) VALUES (?, ?, 'skill', 'Review a patch', 'review-a-patch')", (replacement, owner))
            conn.commit()
        finally:
            conn.close()
        _, _, removed = self.get(f'/artifacts/{artifact}')
        self.assertIn(b'has been removed', removed)
        _, _, reused = self.get(f'/u/{owner}/skills/review-a-patch')
        self.assertIn(b'/artifacts/' + replacement.encode(), reused)
        _, _, replacement_page = self.get(f'/artifacts/{replacement}')
        self.assertNotIn(f'/#/practices/{owner_bot_new}'.encode(), replacement_page)
        _, _, context = self.get(f'/api/practices/{owner_bot_new}/context')
        self.assertIn(b'"id":"' + artifact.encode() + b'"', context)
        self.assertIn(b'"removed":true', context)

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
            self.assertEqual(json.loads(body), {"signedIn": False, "loginAvailable": True, "localLoginAvailable": False, "displayName": None})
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

                artifact_id = '81818181-8181-4181-8181-818181818181'
                client.request("GET", "/auth/google/start?about=" + artifact_id)
                subject_start = client.getresponse()
                subject_state = parse_qs(urlsplit(subject_start.getheader("Location")).query)["state"][0]
                subject_cookies = "; ".join(item.split(";", 1)[0] for item in subject_start.msg.get_all("Set-Cookie"))
                with patch.object(google_login, "google_subject", return_value="http-test-subject"):
                    client.request("GET", "/auth/google/callback?code=simulated&state=" + subject_state, headers={"Cookie": subject_cookies})
                    subject_callback = client.getresponse()
                    self.assertEqual(subject_callback.status, 303)
                    self.assertEqual(subject_callback.getheader("Location"), "/#/?about=" + artifact_id)
            finally:
                client.close()

    def test_local_atproto_publication_flow_persists_site_and_repository_records(self):
        import http.client
        from server import atproto

        did = "did:plc:abcdefghijklmnopqrstuvwxyz123456"
        pds = "https://pds.example.test"
        with patch.dict(os.environ, OPEN_PRACTICES_DEV_AUTH="1"):
            client = http.client.HTTPConnection("127.0.0.1", self.httpd.server_port)
            try:
                client.request("GET", "/auth/local/sign-in", headers={"Sec-Fetch-Site":"none"})
                signin = client.getresponse()
                self.assertEqual(signin.status, 303)
                cookie = next(value.split(";", 1)[0] for value in signin.msg.get_all("Set-Cookie") if value.startswith("__Host-op-session="))
            finally:
                client.close()

            def api(method, path, payload=None):
                headers = {"Cookie":cookie,"Origin":self.base,"Content-Type":"application/json","Accept":"application/json"}
                request = urllib.request.Request(self.base + path, method=method, headers=headers,
                    data=json.dumps(payload).encode() if payload is not None else None)
                try:
                    with urllib.request.urlopen(request) as response:
                        return response.status, json.loads(response.read()) if response.status != 204 else {}
                except urllib.error.HTTPError as response:
                    return response.code, json.loads(response.read())

            _, _, session = self.get("/auth/session", {"Cookie":cookie})
            profile_id = json.loads(session)["profileId"]
            proof = {}
            def fake_request(url, method, payload=None):
                if url.endswith("/com.atproto.repo.getRecord") and method == "GET":
                    if payload.get("collection") == atproto.IDENTITY_PROOF:
                        return {"value": proof}
                    return {"uri":f"at://{did}/{payload['collection']}/{payload['rkey']}","cid":"b"+"a"*30,"value":queued[payload['rkey']]}
                raise AssertionError(f"Unexpected AT Protocol request: {url}")
            queued = {}
            with patch.object(atproto, "resolve_did", return_value=(did,pds)), patch.object(atproto, "resolve_handle", return_value={"did":did}), patch.object(atproto, "_request", side_effect=fake_request):
                status, challenge = api("POST", "/api/atproto/link", {"did":did})
                self.assertEqual(status, 200)
                proof.update({"$type":atproto.IDENTITY_PROOF,"did":did,"handle":"writer.example","challenge":challenge["challenge"],"createdAt":"2026-12-07T00:00:00Z"})
                self.assertEqual(api("POST", "/api/atproto/verify", {"challengeId":challenge["challengeId"]})[0], 200)

                paragraph = {"root":{"type":"root","version":1,"children":[{"type":"paragraph","version":1,"children":[{"type":"text","version":1,"text":"I give the model one small example."}]}]}}
                status, post = api("POST", "/api/practices", {"body":paragraph})
                self.assertEqual(status, 201)
                post_id = post["item"]["id"]
                self.assertEqual(post["atproto"]["pending"], 1)
                status, comment = api("POST", f"/api/practices/{post_id}/replies", {"body":paragraph})
                self.assertEqual(status, 201)
                self.assertEqual(comment["item"]["practice_id"], post_id)
                status, _ = api("POST", f"/api/practices/{post_id}/like")
                self.assertEqual(status, 200)

                status, skill = api("POST", "/api/artifacts", {"category":"skill","title":"Show a small example","description":"Use when the request is ambiguous.","instructions":json.dumps(paragraph)})
                self.assertEqual(status, 201)
                skill_id = skill["item"]["id"]
                status, bundle = api("POST", "/api/artifacts", {"category":"bundle","title":"Research setup","instructions":json.dumps(paragraph)})
                self.assertEqual(status, 201)
                bundle_id = bundle["item"]["id"]
                self.assertEqual(api("POST", f"/api/artifacts/{skill_id}/use")[0], 200)

                status, _, catalog = self.get("/api/skills")
                self.assertEqual(status, 200)
                catalog = json.loads(catalog)
                self.assertEqual(catalog["items"][0]["id"], skill_id)
                status, _, detail = self.get(f"/api/artifacts/{bundle_id}")
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(detail)["item"]["category"], "bundle")

                conn = atproto_db = None
                from server.db import get_db
                atproto_db = get_db()
                try:
                    pending = atproto_db.execute("SELECT id,collection,rkey,record_json FROM atproto_outbox WHERE profile_id=?", (profile_id,)).fetchall()
                    self.assertEqual(len(pending), 6)
                    for row in pending:
                        queued[row["rkey"]] = json.loads(row["record_json"])
                        uri = f"at://{did}/{row['collection']}/{row['rkey']}"
                        result = api("POST", "/api/atproto/ack", {"id":row["id"],"uri":uri,"cid":"b"+"a"*30})
                        self.assertEqual(result[0], 200, result[1])
                    records = atproto_db.execute("SELECT record_type,collection,uri FROM atproto_records WHERE profile_id=?", (profile_id,)).fetchall()
                    self.assertEqual(len(records), 6)
                    values = atproto_db.execute("SELECT COUNT(*) FROM atproto_outbox WHERE profile_id=?", (profile_id,)).fetchone()[0]
                    self.assertEqual(values, 0)
                    self.assertEqual({row["collection"] for row in records}, {"xyz.exe.open-practices.post","xyz.exe.open-practices.artifact","xyz.exe.open-practices.reaction"})
                finally:
                    atproto_db.close()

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
