import base64
import io
import json
import sqlite3
import unittest
from unittest.mock import patch

from server.db import initialize_schema
from server.listings import add_listing, delete_listing, get_listing_readme, handle_routes, list_profile_listings, parse_github_source, read_public_documentation, verify_public_source, SourceVerificationError


class RouteHandler:
    def __init__(self, command, headers=None, body=b""):
        self.command = command
        self.headers = headers or {}
        self.rfile = io.BytesIO(body)
        self.response = None

    def send_json(self, status, data):
        self.response = status, data


class ListingsTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        initialize_schema(self.conn)
        self.conn.execute("INSERT INTO profiles(id, google_subject) VALUES ('profile-1', 'subject-1')")

    def tearDown(self):
        self.conn.close()

    def test_accepts_repo_and_preserves_folder_and_branch(self):
        self.assertEqual(parse_github_source("https://github.com/owner/repo"), ("owner", "repo", "", "", "https://github.com/owner/repo"))
        self.assertEqual(parse_github_source("https://github.com/owner/repo/tree/main/folder/sub"), ("owner", "repo", "folder/sub", "main", "https://github.com/owner/repo/tree/main/folder/sub"))

    def test_rejects_lookalike_and_file_urls(self):
        for url in (
            "https://github.com.evil.invalid/owner/repo",
            "http://github.com/owner/repo",
            "https://github.com/owner/repo/blob/main/file.md",
            "https://github.com/owner/repo/../../secret",
            "https://github.com/owner/repo?tab=readme",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                parse_github_source(url)

    def test_listing_is_category_selected_and_removable_without_touching_practice_data(self):
        item = add_listing(self.conn, "profile-1", "skill", "https://github.com/owner/repo/tree/main/skills", None)
        self.conn.execute("INSERT INTO practices(id, author_profile_id, body, published_at, updated_at) VALUES ('practice-1', 'profile-1', '{\"root\":{}}', 'now', 'now')")
        self.conn.commit()
        self.assertEqual(item["category"], "skill")
        self.assertEqual(item["sourceUrl"], "https://github.com/owner/repo/tree/main/skills")
        self.assertEqual(len(list_profile_listings(self.conn, "profile-1", "skill")), 1)
        self.assertEqual(list_profile_listings(self.conn, "profile-1", "bundle"), [])
        self.assertTrue(delete_listing(self.conn, "profile-1", item["id"]))
        self.assertEqual(self.conn.execute("SELECT id FROM practices").fetchone()[0], "practice-1")

    def test_migrated_listing_reads_and_deletes_use_canonical_artifact(self):
        legacy = add_listing(self.conn, "profile-1", "skill", "https://github.com/owner/repo", "Old title")
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,source_url,github_owner,github_repo,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                          (legacy["id"],"profile-1","skill","Current title","current-title","https://github.com/owner/new-repo","owner","new-repo","now"))
        self.conn.commit()
        items=list_profile_listings(self.conn,"profile-1","skill")
        self.assertEqual(len(items),1)
        self.assertEqual((items[0]["name"],items[0]["sourceUrl"]),("Current title","https://github.com/owner/new-repo"))
        self.assertTrue(delete_listing(self.conn,"profile-1",legacy["id"]))
        self.assertIsNotNone(self.conn.execute("SELECT deleted_at FROM artifacts WHERE id=?",(legacy["id"],)).fetchone()[0])
        self.assertEqual(list_profile_listings(self.conn,"profile-1","skill"),[])

    def test_public_empty_category_returns_examples_without_fetching_readmes(self):
        handler = RouteHandler("GET")
        with patch("server.listings.build_opener") as opener:
            self.assertTrue(handle_routes(handler, self.conn, "/api/profile/profile-1/listings", {"category": ["skill"]}))
        self.assertEqual(handler.response[0], 200)
        self.assertEqual(handler.response[1]["items"], [])
        self.assertEqual(len(handler.response[1]["examples"]["skill"]), 2)
        opener.assert_not_called()

    @patch("server.listings.verify_public_source", side_effect=lambda parsed: parsed)
    @patch("server.google_login.session_owner", return_value="subject-1")
    def test_add_route_uses_current_profile_and_requires_same_origin(self, _session_owner, _verify):
        request = json.dumps({"category": "bundle", "sourceUrl": "https://github.com/owner/repo"}).encode()
        handler = RouteHandler("POST", {"Origin": "https://site.example", "Host": "site.example", "X-Forwarded-Proto": "https", "Content-Length": str(len(request))}, request)
        self.assertTrue(handle_routes(handler, self.conn, "/api/listings", {}))
        self.assertEqual(handler.response[0], 201)
        self.assertEqual(handler.response[1]["item"]["profileId"], "profile-1")

        cross_site = RouteHandler("POST", {"Origin": "https://attacker.example", "Host": "site.example"}, request)
        self.assertTrue(handle_routes(cross_site, self.conn, "/api/listings", {}))
        self.assertEqual(cross_site.response[0], 403)

    @patch("server.listings.verify_public_source")
    @patch("server.google_login.session_owner", return_value="subject-1")
    def test_add_verifies_public_source_before_taking_write_lock(self, _session_owner, verify):
        verify.side_effect=lambda parsed: self.assertFalse(self.conn.in_transaction) or parsed
        request=json.dumps({"category":"skill","sourceUrl":"https://github.com/owner/repo"}).encode()
        handler=RouteHandler("POST",{"Origin":"https://site.example","Host":"site.example","X-Forwarded-Proto":"https","Content-Length":str(len(request))},request)
        handle_routes(handler,self.conn,"/api/listings",{})
        self.assertEqual(handler.response[0],201)

    @patch("server.listings.build_opener")
    def test_readme_is_requested_from_trusted_api_with_folder_and_ref(self, build_opener):
        item = add_listing(self.conn, "profile-1", "bundle", "https://github.com/owner/repo/tree/release/skills")
        body = base64.b64encode(b"# Skill readme").decode()
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def geturl(self): return "https://api.github.com/repos/owner/repo/contents/skills/README.md?ref=release"
            def read(self, size): return json.dumps({"encoding": "base64", "content": body}).encode()
        opener = build_opener.return_value
        opener.open.return_value = Response()
        self.assertEqual(get_listing_readme(self.conn, item["id"]), "# Skill readme")
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.github.com/repos/owner/repo/contents/skills/README.md?ref=release")

    @patch("server.listings._github_json", return_value=[])
    def test_public_source_verification_checks_exact_folder_and_ref(self, github):
        verify_public_source(parse_github_source("https://github.com/owner/repo/tree/release/skills/tools"))
        github.assert_called_once_with("/repos/owner/repo/contents/skills/tools?ref=release")

    @patch("server.listings._github_json", side_effect=[SourceVerificationError("That repository or folder is missing or not publicly accessible."), []])
    def test_public_source_verification_resolves_slash_bearing_branch(self, github):
        original=parse_github_source("https://github.com/owner/repo/tree/feature/review/skills")
        resolved=verify_public_source(original)
        self.assertEqual(resolved,("owner","repo","skills","feature/review",original[4]))
        self.assertEqual([call.args[0] for call in github.call_args_list],[
            "/repos/owner/repo/contents/review/skills?ref=feature",
            "/repos/owner/repo/contents/skills?ref=feature%2Freview",
        ])

    @patch("server.listings._github_json")
    def test_human_documentation_uses_required_filename_precedence(self, github):
        import base64
        github.side_effect = [SourceVerificationError("missing or not publicly accessible"),
                              {"encoding": "base64", "content": base64.b64encode(b"# Human guide").decode()}]
        self.assertEqual(read_public_documentation("owner", "repo", "folder", "release"), ("README.md", "# Human guide"))
        self.assertEqual([call.args[0] for call in github.call_args_list], [
            "/repos/owner/repo/contents/folder/open-practices.md?ref=release",
            "/repos/owner/repo/contents/folder/README.md?ref=release",
        ])


if __name__ == "__main__":
    unittest.main()
