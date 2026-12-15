import io
import json
import sqlite3
import unittest
from unittest.mock import patch

from server.db import initialize_schema
from server.public_artifacts import handle_route


class Handler:
    command = "GET"
    headers = {"Host": "example.test", "X-Forwarded-Proto": "https"}

    def __init__(self):
        self.wfile = io.BytesIO()
        self.headers_sent = {}

    def send_response(self, status):
        self.status = status

    def send_header(self, key, value):
        self.headers_sent[key] = value

    def end_headers(self):
        pass


class PublicSharePageTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        initialize_schema(self.conn)
        self.conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES(?,?,?)",
                          ("11111111-1111-4111-8111-111111111111", "writer", "A Writer"))
        self.practice = "22222222-2222-4222-8222-222222222222"
        self.comment = "33333333-3333-4333-8333-333333333333"
        body = json.dumps({"root": {"type": "root", "children": [{"type": "paragraph", "children": [
            {"type": "text", "text": "Useful post & a <script> tag"}]}]}})
        self.conn.execute("INSERT INTO practices(id,author_profile_id,body,published_at,updated_at,kind) VALUES(?,?,?,?,?,?)",
                          (self.practice, "11111111-1111-4111-8111-111111111111", body, "2026-12-14T00:00:00Z", "2026-12-14T00:00:00Z", "question"))
        self.conn.execute("INSERT INTO practice_replies(id,practice_id,author_profile_id,body,published_at,updated_at) VALUES(?,?,?,?,?,?)",
                          (self.comment, self.practice, "11111111-1111-4111-8111-111111111111", body, "2026-12-14T00:01:00Z", "2026-12-14T00:01:00Z"))
        self.artifact = "44444444-4444-4444-8444-444444444444"
        self.artifact_comment = "55555555-5555-4555-8555-555555555555"
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,description) VALUES(?,?,?,?,?,?)",
                          (self.artifact, "11111111-1111-4111-8111-111111111111", "skill", "Helpful Skill", "helpful-skill", "Useful instructions"))
        self.conn.execute("INSERT INTO practice_replies(id,artifact_id,author_profile_id,body,published_at,updated_at) VALUES(?,?,?,?,?,?)",
                          (self.artifact_comment, self.artifact, "11111111-1111-4111-8111-111111111111", body, "2026-12-14T00:02:00Z", "2026-12-14T00:02:00Z"))
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def _connect_git_source(self, folder="skills/review"):
        self.conn.execute("UPDATE artifacts SET source_url=?,github_owner=?,github_repo=?,github_folder=?,github_ref=? WHERE id=?",
                          ("https://github.com/writer/practices/tree/a123456789", "writer", "practices", folder, "a123456789", self.artifact))
        self.conn.execute("INSERT INTO git_sources(id,profile_id,source_url,github_owner,github_repo,repo_id,branch,sha) VALUES(?,?,?,?,?,?,?,?)",
                          ("source-1", "11111111-1111-4111-8111-111111111111", "https://github.com/writer/practices", "writer", "practices", "1", "main", "a123456789"))
        self.conn.execute("INSERT INTO git_source_items(id,source_id,item_key,kind,path,artifact_id) VALUES(?,?,?,?,?,?)",
                          ("item-1", "source-1", "review", "skill", folder, self.artifact))
        self.conn.commit()

    def test_managed_article_renders_live_markdown_without_frontmatter_in_html_and_fragment(self):
        self._connect_git_source()
        source = "---\nopen_practices:\n  title: Review a patch\n  agents: [codex]\n---\n\n# My approach\n\nI use this every day."
        with patch("server.skill_sources._read_raw", return_value=source) as read:
            detail = Handler()
            self.assertTrue(handle_route(detail, self.conn, f"/artifacts/{self.artifact}"))
            html = detail.wfile.getvalue().decode()
            self.assertIn("My approach", html)
            self.assertIn("I use this every day.", html)
            self.assertNotIn("open_practices:", html)
            self.assertEqual(read.call_args.args[-1], "skills/review/open-practices.md")

            fragment = Handler()
            self.assertTrue(handle_route(fragment, self.conn, f"/artifacts/{self.artifact}", "view=reader"))
            self.assertEqual(fragment.status, 200)
            self.assertIn("My approach", fragment.wfile.getvalue().decode())
            self.assertNotIn("agents: [codex]", fragment.wfile.getvalue().decode())

    def test_managed_article_does_not_serve_cached_text_when_source_is_private(self):
        self._connect_git_source("")
        from server.skill_sources import _SkillFileMissing
        with patch("server.skill_sources._read_raw", side_effect=_SkillFileMissing("private")):
            fragment = Handler()
            self.assertTrue(handle_route(fragment, self.conn, f"/artifacts/{self.artifact}", "view=reader"))
            self.assertEqual(fragment.status, 200)
            self.assertNotIn("Cached private text", fragment.wfile.getvalue().decode())

    def test_practice_share_has_crawlable_metadata_and_app_fallback(self):
        handler = Handler()
        self.assertTrue(handle_route(handler, self.conn, f"/practices/{self.practice}"))
        html = handler.wfile.getvalue().decode()
        self.assertEqual(handler.status, 200)
        self.assertIn('property="og:title" content="Question by A Writer · Open Practices"', html)
        self.assertIn('property="og:url" content="https://example.test/practices/' + self.practice + '"', html)
        self.assertIn('name="twitter:card" content="summary_large_image"', html)
        self.assertIn('https://example.test/social-preview.png', html)
        self.assertIn('data-app-redirect="/#/practices/' + self.practice + '"', html)
        self.assertIn("Useful post &amp; a &lt;script&gt; tag", html)
        self.assertNotIn("Useful post & <script> tag", html)

    def test_comment_share_uses_comment_excerpt_and_keeps_comment_permalink(self):
        handler = Handler()
        query = "comment=" + self.comment
        self.assertTrue(handle_route(handler, self.conn, f"/practices/{self.practice}", query))
        html = handler.wfile.getvalue().decode()
        self.assertIn('property="og:title" content="Comment on Question by A Writer · Open Practices"', html)
        self.assertIn('property="og:url" content="https://example.test/practices/' + self.practice + '?comment=' + self.comment + '"', html)
        self.assertIn('data-app-redirect="/#/practices/' + self.practice + '?comment=' + self.comment + '"', html)

    def test_artifact_comment_share_has_comment_preview_and_opens_in_app(self):
        handler = Handler()
        self.assertTrue(handle_route(handler, self.conn, f"/artifacts/{self.artifact}", "comment=" + self.artifact_comment))
        html = handler.wfile.getvalue().decode()
        self.assertIn('property="og:title" content="Comment on Helpful Skill · Open Practices"', html)
        self.assertIn('Useful post &amp; a &lt;script&gt; tag', html)
        self.assertIn('property="og:url" content="https://example.test/artifacts/' + self.artifact + '?comment=' + self.artifact_comment + '"', html)
        self.assertIn('data-app-redirect="/#/artifacts/' + self.artifact + '?comment=' + self.artifact_comment + '"', html)
        self.assertNotIn('<h1>Helpful Skill</h1>', html)


if __name__ == "__main__":
    unittest.main()
