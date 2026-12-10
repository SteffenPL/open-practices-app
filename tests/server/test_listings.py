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

    @patch("server.listings.verify_public_source", side_effect=lambda parsed, **_: parsed)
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
        verify.side_effect=lambda parsed, **_: self.assertFalse(self.conn.in_transaction) or parsed
        request=json.dumps({"category":"skill","sourceUrl":"https://github.com/owner/repo"}).encode()
        handler=RouteHandler("POST",{"Origin":"https://site.example","Host":"site.example","X-Forwarded-Proto":"https","Content-Length":str(len(request))},request)
        handle_routes(handler,self.conn,"/api/listings",{})
        self.assertEqual(handler.response[0],201)

    @patch("server.listings.verify_public_source")
    @patch("server.google_login.session_owner", return_value=None)
    def test_unauthenticated_add_does_not_contact_github(self, _session_owner, verify):
        request=json.dumps({"category":"skill","sourceUrl":"https://github.com/owner/repo"}).encode()
        handler=RouteHandler("POST",{"Origin":"https://site.example","Host":"site.example","X-Forwarded-Proto":"https","Content-Length":str(len(request))},request)
        handle_routes(handler,self.conn,"/api/listings",{})
        self.assertEqual(handler.response[0],401)
        verify.assert_not_called()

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

    def test_legacy_readme_uses_current_artifact_source_and_hides_removed_artifact(self):
        legacy=add_listing(self.conn,"profile-1","skill","https://github.com/owner/old")
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,source_url,github_owner,github_repo,github_folder,github_ref) VALUES(?,?,?,?,?,?,?,?,?,?)",
                          (legacy["id"],"profile-1","skill","Current","current","https://github.com/owner/new/tree/feature/review/docs","owner","new","docs","feature/review")); self.conn.commit()
        with patch("server.listings._readme",return_value="current docs") as readme:
            self.assertEqual(get_listing_readme(self.conn,legacy["id"]),"current docs")
        readme.assert_called_once_with("owner","new","docs","feature/review")
        self.conn.execute("UPDATE artifacts SET source_url=NULL,github_owner=NULL,github_repo=NULL,github_folder='',github_ref='' WHERE id=?",(legacy["id"],)); self.conn.commit()
        with patch("server.listings._readme") as readme:
            self.assertIsNone(get_listing_readme(self.conn,legacy["id"]))
        readme.assert_not_called()
        self.conn.execute("UPDATE artifacts SET source_url='https://github.com/owner/new/tree/feature/review/docs',github_owner='owner',github_repo='new',github_folder='docs',github_ref='feature/review' WHERE id=?",(legacy["id"],)); self.conn.commit()
        self.conn.execute("UPDATE artifacts SET deleted_at='now' WHERE id=?",(legacy["id"],)); self.conn.commit()
        with patch("server.listings._readme") as readme:
            self.assertIsNone(get_listing_readme(self.conn,legacy["id"]))
        readme.assert_not_called()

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

    @patch("server.listings._github_json", side_effect=SourceVerificationError("That repository or folder is missing or not publicly accessible."))
    def test_unknown_repository_or_folder_is_rejected(self, github):
        with self.assertRaisesRegex(SourceVerificationError,"missing or not publicly accessible"):
            verify_public_source(parse_github_source("https://github.com/owner/missing"))
        github.assert_called_once()

    @patch("server.listings._github_json", side_effect=SourceVerificationError("That repository or folder is private or GitHub denied anonymous access."))
    def test_private_repository_fails_without_trying_alternate_folder_refs(self, github):
        with self.assertRaisesRegex(SourceVerificationError,"private"):
            verify_public_source(parse_github_source("https://github.com/owner/private/tree/main/skill"))
        github.assert_called_once()

    @patch("server.listings._github_json", return_value={"message":"Expected a folder"})
    def test_non_directory_repository_response_is_not_accepted(self, github):
        with self.assertRaisesRegex(SourceVerificationError,"must point to a public repository or folder"):
            verify_public_source(parse_github_source("https://github.com/owner/repo"))
        github.assert_called_once()

    @patch("server.listings._github_json", side_effect=SourceVerificationError("GitHub could not verify this source right now. Retry in a moment."))
    def test_transient_source_verification_failure_is_retryable(self, github):
        with self.assertRaisesRegex(SourceVerificationError,"Retry"):
            verify_public_source(parse_github_source("https://github.com/owner/repo/tree/main/skill"))
        github.assert_called_once()

    @patch("server.listings._github_json")
    def test_human_documentation_uses_required_filename_precedence(self, github):
        import base64
        github.side_effect = [SourceVerificationError("missing or not publicly accessible"),
                              {"encoding": "base64", "content": base64.b64encode(b"# Human guide").decode()}]
        self.assertEqual(read_public_documentation("owner", "repo", "folder", "release"), ("README.md", "# Human guide", None))
        self.assertEqual([call.args[0] for call in github.call_args_list], [
            "/repos/owner/repo/contents/folder/open-practices.md?ref=release",
            "/repos/owner/repo/contents/folder/README.md?ref=release",
        ])

    @patch("server.listings.build_opener")
    def test_github_json_does_not_truncate_regular_sized_repository_directory(self, build_opener):
        payload=json.dumps([{"name":str(index)+"x"*900,"type":"file"} for index in range(800)]).encode()
        class Response:
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def geturl(self): return "https://api.github.com/repos/owner/repo/contents"
            def read(self,size):
                self.requested_size=size
                return payload[:size]
        response=Response(); build_opener.return_value.open.return_value=response
        from server.listings import _github_json
        rows=_github_json("/repos/owner/repo/contents")
        self.assertEqual(len(rows),800)
        self.assertGreater(response.requested_size,512_000)


if __name__ == "__main__":
    unittest.main()
