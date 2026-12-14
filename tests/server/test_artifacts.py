import io
import json
import sqlite3
import unittest
from unittest.mock import patch

from server.artifacts import handle_routes
from server.db import initialize_schema


class Handler:
    def __init__(self, method, payload=None, headers=None):
        self.command = method
        self.payload = json.dumps(payload).encode() if payload is not None else b""
        self.rfile = io.BytesIO(self.payload)
        self.headers = {"Origin": "https://example.test", "Host": "example.test", "X-Forwarded-Proto": "https", "Content-Length": str(len(self.payload)), **(headers or {})}
        self.response = None
    def send_response(self, status): self.response = status, {}
    def send_header(self, *_): pass
    def end_headers(self): pass
    def send_json(self, status, data): self.response = status, data


class ArtifactApiTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        initialize_schema(self.conn)
        self.conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES ('profile-1','subject-1','Author')")
        self.conn.commit()

    def tearDown(self): self.conn.close()

    def test_public_bot_avatar_uses_name_gray_and_decorative_owner_badge(self):
        from server.public_artifacts import _attribution, _avatar_color

        shade = 64 + ord("🤖") % 51
        self.assertEqual(_avatar_color("🤖"), f"#{shade:02x}{shade:02x}{shade:02x}")
        markup = _attribution("🤖 Helper", "profile-1", "2026-12-10T16:31:01Z", bot=True,
                              owner_name="Owner", owner_picture="https://example.test/owner.png")
        self.assertIn('class="artifact-bot-avatar"', markup)
        self.assertIn(f'background-color:#{_avatar_color("🤖 Helper")[1:]}', markup)
        self.assertIn('aria-label="🤖 Helper by Owner"', markup)
        self.assertIn('(by <a href="/#/profile/profile-1">Owner</a>)', markup)
        self.assertIn('class="artifact-bot-owner-avatar" aria-hidden="true"', markup)
        self.assertIn('class="artifact-owner-avatar-image" src="https://example.test/owner.png"', markup)
        self.assertNotIn('artifact-bot-owner-avatar" href=', markup)

    def test_public_page_loads_script_to_hide_broken_custom_avatars(self):
        from server.public_artifacts import _page

        self.assertIn('<script src="/artifact-avatars.js" defer></script>', _page("Test", ""))

    def test_public_attribution_uses_compact_utc_fallback_and_share_links_keep_a_noscript_destination(self):
        from server.public_artifacts import _attribution, _share_action, _time_label

        markup = _attribution("Writer", "profile-1", "2026-12-10T16:31:01Z", kind="question")
        self.assertIn('content-kind-badge content-kind-question', markup)
        self.assertIn('<time class="artifact-time" datetime="2026-12-10T16:31:01Z" data-local-time>2026-12-10 4:31 PM</time>', markup)
        share = _share_action("/#/practices/practice-1?comment=reply-1", "Share comment")
        self.assertIn('href="/#/practices/practice-1?comment=reply-1"', share)
        self.assertIn('data-share-url="/#/practices/practice-1?comment=reply-1"', share)
        self.assertIn('aria-label="Share comment"', share)

    def test_bundle_links_are_visible_from_both_practice_and_artifact(self):
        from server.artifacts import read_artifacts
        from server.practices import get_practice

        bundle_id = "55555555-5555-4555-8555-555555555555"
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug) VALUES(?,?,?,?,?)",
                          (bundle_id, "profile-1", "bundle", "Release kit", "release-kit"))
        self.conn.execute("INSERT INTO practices(id,author_profile_id,body,published_at,updated_at) VALUES(?,?,?,?,?)",
                          ("practice-1", "profile-1", '{"root":{"type":"root","children":[]}}', "2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z"))
        self.conn.execute("INSERT INTO bundle_practices(bundle_id,practice_id,position) VALUES(?,?,?)", (bundle_id, "practice-1", 0))
        self.conn.commit()

        practice = get_practice(self.conn, "practice-1")
        bundle = read_artifacts(self.conn, "a.id=?", (bundle_id,))[0]
        self.assertEqual(practice["bundle_links"], [{"id": bundle_id, "title": "Release kit", "permalink": f"/artifacts/{bundle_id}"}])
        self.assertEqual(bundle["practices"][0]["practice_id"], "practice-1")

    @patch("server.google_login.session_owner", return_value=None)
    def test_global_category_endpoint_returns_cards_across_profiles(self, _session):
        self.conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES ('profile-2','subject-2','Second')")
        skill_id = "44444444-4444-4444-8444-444444444444"
        bundle_id = "55555555-5555-4555-8555-555555555555"
        self.conn.executemany(
            "INSERT INTO artifacts(id,profile_id,category,title,slug,description,source_url,github_owner,github_repo) VALUES(?,?,?,?,?,?,?,?,?)",
            [
                (skill_id, "profile-1", "skill", "Review code", "review-code", "Use for reviews", "https://github.com/a/skills", "a", "skills"),
                (bundle_id, "profile-2", "bundle", "Release kit", "release-kit", "Prepare releases", None, None, None),
            ],
        )
        self.conn.commit()
        handler = Handler("GET")
        self.assertTrue(handle_routes(handler, self.conn, "/api/artifacts", {"category": ["skill"]}))
        self.assertEqual(handler.response[0], 200)
        self.assertEqual([item["id"] for item in handler.response[1]["items"]], [skill_id])
        self.assertEqual(handler.response[1]["items"][0]["description"], "Use for reviews")

        handler = Handler("GET")
        self.assertTrue(handle_routes(handler, self.conn, "/api/artifacts", {"category": ["bundle"]}))
        self.assertEqual([item["id"] for item in handler.response[1]["items"]], [bundle_id])

    def test_global_category_endpoint_rejects_unknown_category(self):
        handler = Handler("GET")
        self.assertTrue(handle_routes(handler, self.conn, "/api/artifacts", {"category": ["practice"]}))
        self.assertEqual(handler.response[0], 400)

    @patch("server.google_login.session_owner", return_value="subject-1")
    def test_reader_description_roundtrips_and_patch_omission_preserves_it(self, _session):
        from server.artifacts import read_artifacts
        rich = {"root": {"type": "root", "version": 1, "children": [{"type": "paragraph", "version": 1, "children": [{"type": "text", "version": 1, "text": "Install the release tools."}]}]}}
        payload = {"category": "bundle", "title": "Release kit", "readerDescription": "A repeatable release setup.", "instructions": json.dumps(rich)}
        created = Handler("POST", payload)
        handle_routes(created, self.conn, "/api/artifacts")
        self.assertEqual(created.response[0], 201)
        artifact_id = created.response[1]["item"]["id"]
        self.assertEqual(read_artifacts(self.conn, "a.id=?", (artifact_id,))[0]["readerDescription"], "A repeatable release setup.")

        # Older API clients omit readerDescription from PATCH; preserve the stored value.
        edited = Handler("PATCH", {"category": "bundle", "title": "Release kit v2", "instructions": json.dumps(rich)})
        handle_routes(edited, self.conn, f"/api/artifacts/{artifact_id}")
        self.assertEqual(edited.response[0], 200)
        saved = self.conn.execute("SELECT reader_description FROM artifacts WHERE id=?", (artifact_id,)).fetchone()[0]
        self.assertEqual(saved, "A repeatable release setup.")

        cleared = Handler("PATCH", {"category": "bundle", "title": "Release kit v2", "readerDescription": "", "instructions": json.dumps(rich)})
        handle_routes(cleared, self.conn, f"/api/artifacts/{artifact_id}")
        self.assertEqual(cleared.response[0], 200)
        self.assertEqual(self.conn.execute("SELECT reader_description FROM artifacts WHERE id=?", (artifact_id,)).fetchone()[0], "")

    @patch("server.artifacts.verify_public_source")
    @patch("server.google_login.session_owner", return_value="subject-1")
    def test_create_edit_delete_and_reuse_short_address_keeps_permanent_identity(self, _verify, _session):
        rich = {"root": {"type": "root", "version": 1, "children": [{"type": "paragraph", "version": 1, "children": [{"type": "text", "version": 1, "text": "Review the change carefully."}]}]}}
        data = {"category": "skill", "title": "Review a patch", "description": "Use for patch reviews", "instructions": json.dumps(rich)}
        first = Handler("POST", data)
        self.assertTrue(handle_routes(first, self.conn, "/api/artifacts"))
        self.assertEqual(first.response[0], 201)
        first_item = first.response[1]["item"]
        self.assertEqual(first_item["slug"], "review-a-patch")
        artifact_id = first_item["id"]
        profile_items=Handler("GET")
        handle_routes(profile_items,self.conn,"/api/profile/profile-1/artifacts")
        self.assertIsNone(profile_items.response[1]["items"][0]["editor"])
        self.conn.execute("INSERT INTO practices(id, author_profile_id, body, published_at, updated_at, subject_artifact_id) VALUES ('practice-about-first', 'profile-1', '{}', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', ?)", (artifact_id,))
        self.conn.commit()
        edited = Handler("PATCH", {**data, "title": "Review pull requests"})
        handle_routes(edited, self.conn, f"/api/artifacts/{artifact_id}")
        self.assertEqual(edited.response[1]["item"]["slug"], "review-pull-requests")
        deleted = Handler("DELETE")
        handle_routes(deleted, self.conn, f"/api/artifacts/{artifact_id}")
        self.assertEqual(deleted.response[0], 200)
        replacement = Handler("POST", {**data, "title": "Review pull requests"})
        handle_routes(replacement, self.conn, "/api/artifacts")
        self.assertEqual(replacement.response[1]["item"]["slug"], "review-pull-requests")
        self.assertEqual(self.conn.execute("SELECT subject_artifact_id FROM practices WHERE id='practice-about-first'").fetchone()[0], artifact_id)
        row = self.conn.execute("SELECT id, deleted_at, instructions FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
        self.assertEqual(row["id"], artifact_id)
        self.assertTrue(row["deleted_at"])
        self.assertEqual(row["instructions"], "")
        listed=Handler("GET")
        handle_routes(listed,self.conn,"/api/profile/profile-1/artifacts")
        self.assertEqual(listed.response[0],200)
        replacement_item=listed.response[1]["items"][0]
        self.assertEqual(replacement_item["title"],"Review pull requests")
        self.assertIsNone(replacement_item["editor"])

    @patch("server.artifacts.verify_public_source")
    @patch("server.google_login.session_owner", return_value="subject-1")
    def test_github_only_artifact_accepts_empty_editor_root(self, _verify, _session):
        empty={"root":{"type":"root","version":1,"children":[]}}
        handler=Handler("POST",{"category":"skill","title":"Remote skill","sourceUrl":"https://github.com/owner/repo","instructions":json.dumps(empty)})
        handle_routes(handler,self.conn,"/api/artifacts")
        self.assertEqual(handler.response[0],201)
        saved=self.conn.execute("SELECT instructions FROM artifacts WHERE id=?",(handler.response[1]["item"]["id"],)).fetchone()[0]
        self.assertEqual(saved,"")

    @patch("server.artifacts.verify_public_source", side_effect=ValueError("GitHub could not verify this source right now. Retry in a moment."))
    @patch("server.google_login.session_owner", return_value="subject-1")
    def test_source_verification_failure_returns_retryable_error_without_creating_artifact(self, _verify, _session):
        handler=Handler("POST",{"category":"skill","title":"Remote skill","sourceUrl":"https://github.com/owner/repo"})
        handle_routes(handler,self.conn,"/api/artifacts")
        self.assertEqual(handler.response[0],400)
        self.assertIn("Retry",handler.response[1]["error"])
        self.assertEqual(self.conn.execute("SELECT count(*) FROM artifacts").fetchone()[0],0)

    @patch("server.artifacts.verify_public_source")
    @patch("server.google_login.session_owner", return_value="subject-1")
    def test_github_verification_runs_outside_sqlite_write_transaction(self, _session, _verify):
        _verify.side_effect=lambda parsed, **_: self.assertFalse(self.conn.in_transaction)
        handler=Handler("POST",{"category":"bundle","title":"Build prompt","sourceUrl":"https://github.com/owner/repo"})
        handle_routes(handler,self.conn,"/api/artifacts")
        self.assertEqual(handler.response[0],201)

    @patch("server.artifacts.verify_public_source")
    @patch("server.google_login.session_owner", return_value="subject-1")
    def test_edit_preserves_previously_resolved_slash_branch(self, _session, verify):
        artifact="11111111-1111-4111-8111-111111111111"
        source="https://github.com/owner/repo/tree/feature/review/skills"
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,source_url,github_owner,github_repo,github_folder,github_ref) VALUES(?,?,?,?,?,?,?,?,?,?)",
                          (artifact,"profile-1","bundle","Old","old",source,"owner","repo","skills","feature/review")); self.conn.commit()
        handler=Handler("PATCH",{"category":"bundle","title":"Renamed","sourceUrl":source})
        handle_routes(handler,self.conn,f"/api/artifacts/{artifact}")
        self.assertEqual(handler.response[0],200)
        verify.assert_not_called()
        row=self.conn.execute("SELECT github_folder,github_ref FROM artifacts WHERE id=?",(artifact,)).fetchone()
        self.assertEqual(tuple(row),("skills","feature/review"))

    @patch("server.google_login.session_owner", return_value="subject-1")
    def test_accepts_existing_large_image_attachment_limit(self, _session):
        import base64
        image = b"\x89PNG\r\n\x1a\n" + b"x" * 1_100_000
        body = {"root":{"type":"root","version":1,"children":[{"type":"image","version":1,"src":"data:image/png;base64,"+base64.b64encode(image).decode(),"altText":"attachment"}]}}
        handler=Handler("POST",{"category":"bundle","title":"Image prompt","instructions":json.dumps(body)})
        handle_routes(handler,self.conn,"/api/artifacts")
        self.assertEqual(handler.response[0],201)

    @patch("server.google_login.session_owner", return_value="subject-1")
    def test_requires_text_or_public_source_and_skill_description(self, _session):
        invalid = Handler("POST", {"category": "bundle", "title": "Empty", "instructions": "{}"})
        handle_routes(invalid, self.conn, "/api/artifacts")
        self.assertEqual(invalid.response[0], 400)
        rich = {"root": {"type": "root", "version": 1, "children": [{"type": "paragraph", "version": 1, "children": [{"type": "text", "version": 1, "text": "Do the work"}]}]}}
        no_description = Handler("POST", {"category": "skill", "title": "Skill", "instructions": json.dumps(rich)})
        handle_routes(no_description, self.conn, "/api/artifacts")
        self.assertEqual(no_description.response[0], 400)

    @patch("server.artifacts.verify_public_source")
    @patch("server.bots.resolve_token")
    def test_write_bot_can_create_in_original_scope_and_read_only_cannot_edit(self, resolve, _verify):
        self.conn.execute("INSERT INTO bots(id,owner_profile_id,name,created_at) VALUES ('bot-1','profile-1','Writer bot','now')")
        self.conn.commit()
        resolve.return_value = {"tier":"read-write","profile_id":"profile-1","bot_id":"bot-1"}
        data = {"category":"bundle","title":"Build prompt","sourceUrl":"https://github.com/owner/repo"}
        create = Handler("POST",data,{"Authorization":"Bearer writable"})
        handle_routes(create,self.conn,"/api/artifacts")
        self.assertEqual(create.response[0],201)
        artifact_id=create.response[1]["item"]["id"]
        resolve.return_value = {"tier":"read-only","profile_id":"profile-1","bot_id":"bot-1"}
        denied=Handler("DELETE",headers={"Authorization":"Bearer readonly"})
        handle_routes(denied,self.conn,f"/api/artifacts/{artifact_id}")
        self.assertEqual(denied.response[0],403)

    def test_new_artifact_remains_in_profile_activity_and_export_scope(self):
        artifact_id="33333333-3333-4333-8333-333333333333"
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,source_url) VALUES(?,?,?,?,?,?)",(artifact_id,"profile-1","skill","Review","review","https://github.com/owner/repo"))
        self.conn.commit()
        from server.profiles import list_profile_activity
        from server.export import build_export
        activity=list_profile_activity(self.conn,"profile-1")
        self.assertTrue(any(item["item"]["id"]==artifact_id and item["item"]["title"]=="Review" for item in activity))
        exported=build_export(self.conn,["profile-1"])
        self.assertEqual([item["id"] for item in exported["skills"]],[artifact_id])
        self.assertEqual(exported["artifacts"][0]["title"],"Review")

    def test_text_only_artifact_is_named_and_linked_in_profile_activity(self):
        artifact_id="44444444-4444-4444-8444-444444444444"
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,instructions) VALUES(?,?,?,?,?,?)",(
            artifact_id,"profile-1","bundle","Text prompt","text-prompt",json.dumps({"root":{"type":"root","children":[]}})))
        from server.profiles import list_profile_activity
        item=next(entry["item"] for entry in list_profile_activity(self.conn,"profile-1") if entry["item"]["id"]==artifact_id)
        self.assertEqual(item["title"],"Text prompt")
        self.assertEqual(item["permalink"],f"/artifacts/{artifact_id}")

    @patch("server.google_login.session_owner", return_value="subject-1")
    def test_schema_releases_historical_deleted_artifact_slugs(self, _session):
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,deleted_at) VALUES('77777777-7777-4777-8777-777777777777','profile-1','skill','Old title','review-a-patch','2026-12-01T00:00:00Z')")
        self.conn.commit()
        initialize_schema(self.conn)
        rich = {"root": {"type": "root", "children": [{"type": "paragraph", "children": [{"type": "text", "text": "Review changes."}]}]}}
        create = Handler("POST", {"category": "skill", "title": "Review a patch", "description": "Review code patches", "instructions": json.dumps(rich)})
        handle_routes(create, self.conn, "/api/artifacts")
        self.assertEqual(create.response[0], 201)
        self.assertEqual(create.response[1]["item"]["slug"], "review-a-patch")
        self.assertEqual(self.conn.execute("SELECT slug FROM artifacts WHERE id='77777777-7777-4777-8777-777777777777'").fetchone()[0], "!deleted-77777777-7777-4777-8777-777777777777")

    def test_schema_rerun_skips_tombstone_update_when_no_legacy_rows_need_it(self):
        statements=[]
        self.conn.set_trace_callback(statements.append)
        initialize_schema(self.conn)
        self.conn.set_trace_callback(None)
        self.assertFalse(any(statement.startswith("UPDATE artifacts SET slug") for statement in statements))

    def test_citation_search_and_short_url_resolution_use_current_addresses(self):
        from server.artifact_citations import handle_route
        artifact_id = "33333333-3333-4333-8333-333333333333"
        profile_id = "11111111-1111-4111-8111-111111111111"
        self.conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES(?,?,?)", (profile_id, "citation-owner", "Citation owner"))
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,created_at) VALUES(?,?,?,?,?,?)", (artifact_id, profile_id, "skill", "Review a patch", "review-a-patch", "2026-01-01"))
        self.conn.commit()
        class CitationHandler:
            command = "GET"
            headers = {"Host": "example.test", "X-Forwarded-Proto": "https"}
            def __init__(self): self.response = None
            def send_json(self, status, body): self.response = (status, body)
        search = CitationHandler()
        self.assertTrue(handle_route(search, self.conn, "/api/artifact-citations", {"search": [profile_id + "/skills/rev"]}))
        self.assertEqual(search.response[0], 200)
        item = search.response[1]["items"][0]
        self.assertEqual(item["id"], artifact_id)
        self.assertEqual(item["permalink"], "/artifacts/" + artifact_id)
        self.assertEqual(item["label"], "@" + profile_id + "/skills/review-a-patch")
        pasted = CitationHandler()
        self.assertTrue(handle_route(pasted, self.conn, "/api/artifact-citations", {"url": ["https://example.test/u/" + profile_id + "/skills/review-a-patch"]}))
        self.assertEqual(pasted.response[1]["item"]["id"], artifact_id)
        external = CitationHandler()
        self.assertTrue(handle_route(external, self.conn, "/api/artifact-citations", {"url": ["https://elsewhere.test/artifacts/" + artifact_id]}))
        self.assertIsNone(external.response[1]["item"])
        wrong_port = CitationHandler()
        self.assertTrue(handle_route(wrong_port, self.conn, "/api/artifact-citations", {"url": ["https://example.test:444/artifacts/" + artifact_id]}))
        self.assertIsNone(wrong_port.response[1]["item"])

    def test_public_practice_context_refreshes_generated_label_split_by_formatting(self):
        from server.artifact_citations import citations_for_body, refresh_generated_citation_labels
        artifact_id = "33333333-3333-4333-8333-333333333333"
        profile_id = "11111111-1111-4111-8111-111111111111"
        self.conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES(?,?,?)", (profile_id, "citation-owner", "Citation owner"))
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,created_at) VALUES(?,?,?,?,?,?)", (artifact_id, profile_id, "skill", "Review a patch", "review-a-patch", "2026-01-01"))
        self.conn.commit()
        body = {"root": {"type": "root", "children": [{"type": "paragraph", "children": [{
            "type": "link", "url": "/artifacts/" + artifact_id, "title": "open-practices:artifact-citation",
            "children": [
                {"type": "text", "text": "@11111111-1111-4111-8111-111111111111/skills/review-", "format": 1},
                {"type": "text", "text": "old-name"},
            ],
        }]}]}}
        citations = citations_for_body(self.conn, body)
        self.assertEqual([item["id"] for item in citations], [artifact_id])
        refresh_generated_citation_labels(body, citations)
        children = body["root"]["children"][0]["children"][0]["children"]
        self.assertEqual("".join(child["text"] for child in children), "@11111111-1111-4111-8111-111111111111/skills/review-a-patch")

    @patch("server.google_login.session_owner", return_value="subject-2")
    def test_unrelated_profile_cannot_edit_or_delete(self, _session):
        self.conn.execute("INSERT INTO profiles(id,google_subject) VALUES ('profile-2','subject-2')")
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug) VALUES ('11111111-1111-4111-8111-111111111111','profile-1','bundle','Prompt','prompt')")
        self.conn.commit()
        for method in ("PATCH", "DELETE"):
            handler = Handler(method, {"category":"bundle", "title":"Changed", "instructions":""} if method == "PATCH" else None)
            handle_routes(handler, self.conn, "/api/artifacts/11111111-1111-4111-8111-111111111111")
            self.assertEqual(handler.response[0], 404)

    @patch("server.google_login.session_owner", return_value="subject-1")
    def test_collection_and_detail_urls_enforce_method_path_contract(self, _session):
        rich = {"root":{"type":"root","children":[{"type":"paragraph","children":[{"type":"text","text":"Instructions"}]}]}}
        payload = {"category":"skill","title":"Method contract","description":"Use when testing API contracts","instructions":json.dumps(rich)}
        detail_post=Handler("POST",payload)
        handle_routes(detail_post,self.conn,"/api/artifacts/11111111-1111-4111-8111-111111111111")
        self.assertEqual(detail_post.response[0],405)
        patch_collection=Handler("PATCH",payload)
        handle_routes(patch_collection,self.conn,"/api/artifacts")
        self.assertEqual(patch_collection.response[0],405)
        delete_collection=Handler("DELETE")
        handle_routes(delete_collection,self.conn,"/api/artifacts")
        self.assertEqual(delete_collection.response[0],405)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM artifacts").fetchone()[0],0)

    def test_skill_lookup_includes_agent_read_fields(self):
        artifact="11111111-1111-4111-8111-111111111111"
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug) VALUES(?,?,?,?,?)",(artifact,"profile-1","skill","Review","review")); self.conn.commit()
        handler=Handler("GET")
        handle_routes(handler,self.conn,f"/api/artifacts/{artifact}")
        self.assertEqual(handler.response[1]["item"],{"id":artifact,"title":"Review","permalink":f"/artifacts/{artifact}","removed":False,"category":"skill","readerDescription":"","description":"","sourceUrl":None,"instructionsUrl":f"/artifacts/{artifact}?instructions=1"})

    def test_instructions_url_serves_markdown_without_accept_header(self):
        from server.public_artifacts import handle_route
        skill = "11111111-1111-4111-8111-111111111111"
        self.conn.execute("""INSERT INTO artifacts(id,profile_id,category,title,slug,source_url,github_owner,github_repo,github_folder,github_ref)
            VALUES (?,'profile-1','skill','Review','review','https://github.com/a/tools/tree/main/review','a','tools','review','main')""", (skill,))
        handler = Handler("GET")
        handler.wfile = io.BytesIO()
        with patch("server.listings.read_skill_file", return_value="# Real instructions") as read_file:
            handle_route(handler, self.conn, "/artifacts/" + skill, "instructions=1")
        read_file.assert_called_once_with("a", "tools", "review", "main")
        self.assertEqual(handler.response[0], 200)
        self.assertEqual(handler.wfile.getvalue(), b"# Real instructions")

    def test_missing_upstream_file_serves_authored_instructions_but_outage_does_not(self):
        from server.artifact_markdown import skill_instructions_markdown
        row = {"category": "skill", "github_owner": "a", "github_repo": "tools", "github_ref": "main",
               "github_folder": "", "source_url": "https://github.com/a/tools", "slug": "review",
               "instructions": json.dumps({"root": {"type": "root", "children": [
                   {"type": "paragraph", "children": [{"type": "text", "text": "Review the change."}]}]}})}
        with patch("server.listings.read_skill_file", return_value=None):
            self.assertIn("Review the change.", skill_instructions_markdown(row))
        with patch("server.listings.read_skill_file", side_effect=ValueError("unavailable")):
            with self.assertRaises(ValueError):
                skill_instructions_markdown(row)

    def test_skill_preview_respects_token_scope_before_listing_matches(self):
        from server.bots import issue_token
        artifact = "11111111-1111-4111-8111-111111111111"
        self.conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES ('outside','other','Other')")
        self.conn.execute("""INSERT INTO artifacts(id,profile_id,category,title,slug,github_owner,github_repo,github_ref,github_folder)
            VALUES (?,'outside','skill','Review','review','example','tools','main','review')""", (artifact,))
        _, token = issue_token(self.conn, "profile-1", {"userScope": "own"})
        self.conn.commit()
        endpoint = "/api/artifact-source-preview"
        permalink = "https://example.test/artifacts/" + artifact
        for url, expected in [(permalink, 200), (permalink.replace("example.test", "elsewhere.test"), 404)]:
            handler = Handler("POST", {"sourceUrl": url})
            handle_routes(handler, self.conn, endpoint)
            self.assertEqual(handler.response[0], expected)
        handler = Handler("POST", {"sourceUrl": permalink}, {"Authorization": "Bearer " + token})
        handle_routes(handler, self.conn, endpoint)
        self.assertEqual(handler.response[0], 404)

    @patch("server.skill_sources.discover_skills")
    def test_preview_identifies_existing_folder_listing_for_selected_file(self, discover):
        artifact = "11111111-1111-4111-8111-111111111111"
        self.conn.execute("""INSERT INTO artifacts(id,profile_id,category,title,slug,github_owner,github_repo,github_ref,github_folder)
            VALUES (?,'profile-1','skill','Review','review','example','tools','main','review')""", (artifact,))
        discover.return_value = [{"sourceUrl": "https://github.com/example/tools/blob/main/review/SKILL.md", "title": "Review"}]
        handler = Handler("POST", {"sourceUrl": "github.com/example/tools"})
        handle_routes(handler, self.conn, "/api/artifact-source-preview")
        self.assertEqual(handler.response[1]["candidates"][0]["existingItems"][0]["id"], artifact)

    def test_human_create_from_linked_alias_belongs_to_current_primary(self):
        from server.groups import link_profiles
        self.conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES('profile-2','subject-2','Other')")
        link_profiles(self.conn,"profile-1","profile-2")
        self.conn.commit()
        with patch("server.google_login.session_owner",return_value="subject-2"):
            handler=Handler("POST",{"category":"bundle","title":"Primary-owned","instructions":json.dumps({"root":{"type":"root","children":[{"type":"paragraph","children":[{"type":"text","text":"Create it"}]}]}})})
            handle_routes(handler,self.conn,"/api/artifacts")
        self.assertEqual(handler.response[0],201)
        owner=self.conn.execute("SELECT profile_id FROM artifacts WHERE id=?",(handler.response[1]["item"]["id"],)).fetchone()[0]
        self.assertEqual(owner,"profile-1")

    def test_short_address_preview_uses_verified_login_and_collision_suffix(self):
        self.conn.execute("INSERT INTO github_account_claims(profile_id,github_user_id,github_login,verified_at) VALUES('profile-1','42','verified-login','now')")
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug) VALUES('11111111-1111-4111-8111-111111111111','profile-1','skill','Review','review-a-patch')")
        self.conn.commit()
        handler=Handler("GET")
        handle_routes(handler,self.conn,"/api/artifact-address",{"profileId":["profile-1"],"category":["skill"],"title":["Review a patch"]})
        self.assertEqual(handler.response[1]["shortPath"], "/u/verified-login/skills/review-a-patch-2")

    def test_preview_matches_merged_duplicate_assignment_for_create_and_rename(self):
        from server.groups import link_profiles
        self.conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES('profile-2','subject-2','Other')")
        link_profiles(self.conn,"profile-1","profile-2")
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,created_at) VALUES(?,?,?,?,?,?)",("11111111-1111-4111-8111-111111111111","profile-1","skill","Review","review","2026-01-01"))
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,created_at) VALUES(?,?,?,?,?,?)",("22222222-2222-4222-8222-222222222222","profile-2","skill","Review","review","2026-01-02"))
        self.conn.commit()
        create=Handler("GET")
        handle_routes(create,self.conn,"/api/artifact-address",{"profileId":["profile-1"],"category":["skill"],"title":["Review"]})
        self.assertEqual(create.response[1]["path"],"/u/profile-1/skills/review-2-2")
        rename=Handler("GET")
        handle_routes(rename,self.conn,"/api/artifact-address",{"profileId":["profile-1"],"category":["skill"],"title":["Review"],"exclude":["11111111-1111-4111-8111-111111111111"]})
        self.assertEqual(rename.response[1]["path"],"/u/profile-1/skills/review")

        from server.artifacts import read_artifacts
        second = "22222222-2222-4222-8222-222222222222"
        def second_card():
            return read_artifacts(self.conn, "a.id=?", (second,))[0]
        self.assertIsNone(second_card()["shortPath"])
        self.conn.execute("INSERT INTO github_account_claims(profile_id,github_user_id,github_login,verified_at) VALUES('profile-1','42','reviewer','now')")
        self.assertEqual(second_card()["shortPath"], "/u/reviewer/skills/review-2")

class ArtifactHtmlTests(unittest.TestCase):
    def test_rich_content_escapes_text_and_rejects_unsafe_link_targets(self):
        from server.public_artifacts import _rich_html
        doc = {"root": {"type": "root", "children": [
            {"type": "paragraph", "children": [{"type": "text", "text": "<script>bad</script>"}]},
            {"type": "link", "url": "javascript:alert(1)", "children": [{"type": "text", "text": "unsafe"}]},
        ]}}
        rendered = _rich_html(json.dumps(doc))
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;bad&lt;/script&gt;", rendered)
        self.assertNotIn("javascript:", rendered)

    def test_rich_content_preserves_linebreak_tabs_dividers_and_artifact_citations(self):
        from server.public_artifacts import _rich_html
        artifact = "33333333-3333-4333-8333-333333333333"
        doc = {"root": {"type": "root", "children": [
            {"type": "paragraph", "children": [
                {"type": "text", "text": "before"}, {"type": "linebreak"}, {"type": "text", "text": "after"},
                {"type": "tab"}, {"type": "text", "text": "indented"},
                {"type": "link", "url": f"/artifacts/{artifact}", "children": [{"type": "text", "text": "artifact"}]},
            ]},
            {"type": "horizontalrule"},
        ]}}
        rendered = _rich_html(json.dumps(doc))
        self.assertIn("before<br>after", rendered)
        self.assertIn('<span class="artifact-tab">\t</span>', rendered)
        self.assertIn(f'href="/artifacts/{artifact}"', rendered)
        self.assertIn("<hr>", rendered)

    def test_public_rich_html_keeps_numbered_list_start(self):
        from server.public_artifacts import _rich_html
        doc = {"root": {"type": "root", "children": [{"type": "list", "listType": "number", "start": 4, "children": [{"type": "listitem", "children": [{"type": "text", "text": "fourth"}]}]}]}}
        self.assertIn('<ol start="4">', _rich_html(json.dumps(doc)))

    def test_skill_markdown_quotes_name_and_keeps_internal_artifact_links(self):
        from server.artifact_markdown import artifact_markdown
        artifact = "33333333-3333-4333-8333-333333333333"
        body = {"root":{"type":"root","children":[{"type":"paragraph","children":[
            {"type":"link","url":f"/artifacts/{artifact}","title":"open-practices:artifact-citation","children":[{"type":"text","text":"@ada/skills/review"}]}
        ]}]}}
        rendered=artifact_markdown({"category":"skill","slug":"123","description":"Use for tests","instructions":json.dumps(body)})
        self.assertIn('name: "123"',rendered)
        self.assertIn(f"[@ada/skills/review](/artifacts/{artifact})",rendered)

    def test_skill_markdown_preserves_headings_lists_and_embedded_backticks(self):
        from server.artifact_markdown import instructions_markdown
        document={"root":{"type":"root","children":[
            {"type":"heading","tag":"h2","children":[{"type":"text","text":"Steps"}]},
            {"type":"list","listType":"bullet","children":[{"type":"listitem","children":[{"type":"text","text":"Run `check`"}]}]},
            {"type":"code","children":[{"type":"text","text":"echo ```"}]},
        ]}}
        rendered=instructions_markdown(json.dumps(document))
        self.assertIn("## Steps",rendered)
        self.assertIn("- Run `check`",rendered)
        self.assertIn("````\necho ```\n````",rendered)

    def test_skill_markdown_preserves_punctuated_links_and_nested_lists(self):
        from server.artifact_markdown import instructions_markdown
        document = {"root": {"type": "root", "children": [
            {"type": "paragraph", "children": [{"type": "link", "url": "https://example.test/a)b", "children": [{"type": "text", "text": "reference"}]}]},
            {"type": "list", "listType": "bullet", "children": [
                {"type": "listitem", "children": [{"type": "text", "text": "outer"}, {"type": "list", "listType": "bullet", "children":[{"type":"listitem","children":[{"type":"text","text":"inner"}]}]}]},
            ]},
        ]}}
        rendered = instructions_markdown(json.dumps(document))
        self.assertIn(r"[reference](https://example.test/a\)b)", rendered)
        self.assertIn("- outer\n  - inner", rendered)

    def test_skill_markdown_keeps_dividers_and_numbered_list_start(self):
        from server.artifact_markdown import instructions_markdown
        document = {"root": {"type": "root", "children": [
            {"type": "horizontalrule"},
            {"type": "list", "listType": "number", "start": 4, "children": [{"type": "listitem", "children": [{"type": "text", "text": "fourth"}]}]},
        ]}}
        rendered = instructions_markdown(json.dumps(document))
        self.assertIn("---", rendered)
        self.assertIn("4. fourth", rendered)

    def test_skill_markdown_handles_lexical_paragraph_wrappers_and_nested_ordered_indentation(self):
        from server.artifact_markdown import instructions_markdown
        document = {"root": {"type": "root", "version": 1, "children": [
            {"type": "list", "listType": "number", "start": 10, "children": [
                {"type": "listitem", "value": 10, "children": [
                    {"type": "paragraph", "children": [{"type": "text", "text": "outer"}]},
                    {"type": "list", "listType": "number", "start": 4, "children": [
                        {"type": "listitem", "value": 4, "children": [
                            {"type": "paragraph", "children": [{"type": "text", "text": "inner"}]},
                            {"type": "list", "listType": "bullet", "children": [
                                {"type": "listitem", "children": [{"type": "paragraph", "children": [{"type": "text", "text": "deep"}]}]},
                            ]},
                        ]},
                    ]},
                ]},
            ]},
        ]}}
        rendered = instructions_markdown(json.dumps(document))
        self.assertEqual(rendered, "10. outer\n    4. inner\n       - deep")
        self.assertNotIn("10. \n", rendered)

    def test_skill_markdown_attaches_lexical_sibling_nested_list_wrappers(self):
        from server.artifact_markdown import instructions_markdown

        def paragraph(text):
            return {"type": "paragraph", "children": [{"type": "text", "text": text}]}

        def inner_wrapper():
            return {"type": "listitem", "value": 0, "children": [
                {"type": "paragraph", "children": []},
                {"type": "list", "listType": "bullet", "children": [
                    {"type": "listitem", "value": 1, "children": [paragraph("inner")]},
                ]},
            ]}

        bullet = {"root": {"type": "root", "version": 1, "children": [
            {"type": "list", "listType": "bullet", "children": [
                {"type": "listitem", "value": 1, "children": [paragraph("outer")]},
                inner_wrapper(),
                {"type": "listitem", "value": 2, "children": [paragraph("next")]},
            ]},
        ]}}
        self.assertEqual(instructions_markdown(json.dumps(bullet)), "- outer\n  - inner\n- next")

        ordered = {"root": {"type": "root", "version": 1, "children": [
            {"type": "list", "listType": "number", "start": 10, "children": [
                {"type": "listitem", "value": 10, "children": [paragraph("outer")]},
                inner_wrapper(),
                {"type": "listitem", "value": 11, "children": [paragraph("next")]},
            ]},
        ]}}
        self.assertEqual(instructions_markdown(json.dumps(ordered)), "10. outer\n    - inner\n11. next")

    def test_skill_markdown_preserves_paragraph_boundaries_inside_list_items(self):
        from server.artifact_markdown import instructions_markdown
        document = {"root": {"type": "root", "version": 1, "children": [
            {"type": "list", "listType": "bullet", "children": [
                {"type": "listitem", "value": 1, "children": [
                    {"type": "paragraph", "children": [{"type": "text", "text": "first"}]},
                    {"type": "paragraph", "children": [{"type": "text", "text": "second"}]},
                ]},
            ]},
        ]}}
        self.assertEqual(instructions_markdown(json.dumps(document)), "- first\n\n  second")

class PublicArtifactRouteTests(unittest.TestCase):
    def test_skill_usage_prompt_points_to_exact_github_skill_file(self):
        from server.public_artifacts import _artifact_metadata

        class Handler:
            headers = {"Host": "open-practices.example", "X-Forwarded-Proto": "https"}

        row = {
            "id": "11111111-1111-4111-8111-111111111111",
            "category": "skill",
            "reader_description": "",
            "source_url": "https://github.com/ito-works/jimemo/blob/main/skill/SKILL.md",
        }
        markup = _artifact_metadata(Handler(), row, "/u/ada/skills/jimemo")
        self.assertIn("Use the skill at https://github.com/ito-works/jimemo/blob/main/skill/SKILL.md", markup)

        row["source_url"] = "https://github.com/ito-works/jimemo/blob/main/SKILL.md"
        markup = _artifact_metadata(Handler(), row, "/u/ada/skills/jimemo")
        self.assertIn("Use the skill at https://github.com/ito-works/jimemo/blob/main/SKILL.md", markup)

        row["source_url"] = "https://github.com/ito-works/jimemo/tree/main/skill"
        markup = _artifact_metadata(Handler(), row, "/u/ada/skills/jimemo")
        self.assertIn("Use the Skill at https://open-practices.example/u/ada/skills/jimemo", markup)

        row["category"] = "bundle"
        row["source_url"] = "https://github.com/ito-works/jimemo/blob/main/skill/SKILL.md"
        markup = _artifact_metadata(Handler(), row, "/u/ada/bundles/jimemo")
        self.assertIn("Follow the Bundle setup at https://open-practices.example/u/ada/bundles/jimemo", markup)

    def test_public_detail_and_collection_attribute_current_bot_actors(self):
        import io
        from server.public_artifacts import handle_route
        conn=sqlite3.connect(":memory:"); conn.row_factory=sqlite3.Row; initialize_schema(conn)
        profile="11111111-1111-4111-8111-111111111111"; artifact="33333333-3333-4333-8333-333333333333"
        conn.execute("INSERT INTO profiles(id,google_subject,display_name,picture_url) VALUES(?,?,?,?)",(profile,"public","Owner","https://example.test/owner.png"))
        conn.execute("INSERT INTO bots(id,owner_profile_id,name,picture_url,created_at) VALUES('creator-bot',?,'Creator Bot','https://example.test/creator.png','now')",(profile,))
        conn.execute("INSERT INTO bots(id,owner_profile_id,name,picture_url,created_at) VALUES('editor-bot',?,'Editor Bot','https://example.test/editor.png','now')",(profile,))
        conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,source_url,github_owner,github_repo,actor_type,actor_bot_id,editor_actor_type,editor_bot_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                     (artifact,profile,"skill","Bot skill","bot-skill","https://github.com/owner/repo","owner","repo","bot","creator-bot","bot","editor-bot")); conn.commit()
        class Response:
            command="GET"; headers={}
            def __init__(self): self.wfile=io.BytesIO(); self.out={}
            def send_response(self,status): self.status=status
            def send_header(self,key,value): self.out[key]=value
            def end_headers(self): pass
        detail=Response(); handle_route(detail,conn,f"/artifacts/{artifact}")
        html=detail.wfile.getvalue().decode()
        self.assertIn('class="post-paper artifact-post-paper" data-paper="0"',html)
        self.assertIn("<h1>Bot skill</h1>",html)
        self.assertLess(html.index('>Feed</a>'), html.index('id="public-search"'))
        self.assertIn('href="/">Home</a>', html)
        self.assertNotIn('href="/#/about">', html)
        self.assertIn('href="/#/api">API</a>', html)
        self.assertIn(b">Creator Bot</a>",detail.wfile.getvalue())
        self.assertIn(b'aria-label="Edited by Editor Bot"',detail.wfile.getvalue())
        self.assertIn(b"https://example.test/creator.png",detail.wfile.getvalue())
        self.assertIn(b"(by <a href=\"/#/profile/11111111-1111-4111-8111-111111111111\">Owner</a>)",detail.wfile.getvalue())
        self.assertIn(b'class="content-kind-badge content-kind-skill',detail.wfile.getvalue())
        self.assertIn(b'data-share-url="/artifacts/33333333-3333-4333-8333-333333333333"',detail.wfile.getvalue())
        self.assertIn(b"https://example.test/editor.png",detail.wfile.getvalue())
        collection=Response(); handle_route(collection,conn,f"/u/{profile}/skills")
        self.assertIn(b'data-paper="0"',collection.wfile.getvalue())
        self.assertIn(b">Creator Bot</a>",collection.wfile.getvalue())
        self.assertIn(b"https://example.test/creator.png",collection.wfile.getvalue())
        self.assertIn(b'data-share-url="/artifacts/33333333-3333-4333-8333-333333333333"',collection.wfile.getvalue())
        self.assertNotIn(b"By Owner",collection.wfile.getvalue())
        conn.close()

    def test_upstream_markdown_keeps_safe_links_lists_and_code_fences(self):
        from server.public_artifacts import _markdown_html
        rendered = _markdown_html("See [the guide](https://example.test/setup).\n\n- first\n- second\n\n```sh\necho hello\n```")
        self.assertIn('<a href="https://example.test/setup">the guide</a>', rendered)
        self.assertEqual(rendered.count("<li>"), 2)
        self.assertIn("<pre><code>echo hello</code></pre>", rendered)
        self.assertIn('<ol><li>first step and its continuation</li><li>second step</li></ol>',
                      _markdown_html('1. first step\n   and its continuation\n2. second step'))
        unsafe = _markdown_html("[bad](javascript:alert(1))")
        self.assertNotIn('<a ', unsafe)

    def test_public_rich_html_preserves_tabs_in_paragraphs(self):
        from server.public_artifacts import _rich_html
        document = {"root": {"type": "root", "children": [{"type": "paragraph", "children": [
            {"type": "text", "text": "left"}, {"type": "tab"}, {"type": "text", "text": "right"},
        ]}]}}
        self.assertIn('<span class="artifact-tab">\t</span>', _rich_html(json.dumps(document)))

    def test_accept_quality_controls_markdown_negotiation(self):
        from server.public_artifacts import _prefers_markdown
        self.assertTrue(_prefers_markdown("text/markdown"))
        self.assertFalse(_prefers_markdown("text/html, text/markdown;q=0"))
        self.assertFalse(_prefers_markdown("text/html, text/markdown;q=0.2"))
        self.assertTrue(_prefers_markdown("text/html;q=0, text/markdown;q=0.8"))
        self.assertFalse(_prefers_markdown("*/*"))

    def test_public_responses_revalidate_after_artifact_changes(self):
        import io
        from server.public_artifacts import handle_route
        conn=sqlite3.connect(":memory:"); conn.row_factory=sqlite3.Row; initialize_schema(conn)
        profile="11111111-1111-4111-8111-111111111111"; artifact="33333333-3333-4333-8333-333333333333"
        conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES(?,?,?)",(profile,"public","Author"))
        conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug) VALUES(?,?,?,?,?)",(artifact,profile,"bundle","Prompt","prompt")); conn.commit()
        class Response:
            command="GET"
            headers={}
            def __init__(self): self.wfile=io.BytesIO(); self.headers_out={}
            def send_response(self,status): self.status=status
            def send_header(self,key,value): self.headers_out[key]=value
            def end_headers(self): pass
        response=Response(); handle_route(response,conn,f"/artifacts/{artifact}")
        self.assertEqual(response.headers_out["Cache-Control"], "public, max-age=0, must-revalidate")
        conn.close()

    @patch("server.public_artifacts.read_public_documentation", return_value=("README.md", "# Human guide\n\n[Setup](./setup.md)\n\nUse <care>fully.", "https://github.com/owner/repo/blob/feature/review/docs/README.md"))
    def test_public_detail_does_not_eagerly_load_github_documentation(self, read_docs):
        import io
        from server.public_artifacts import handle_route
        conn=sqlite3.connect(":memory:"); conn.row_factory=sqlite3.Row; initialize_schema(conn)
        profile="11111111-1111-4111-8111-111111111111"; artifact="33333333-3333-4333-8333-333333333333"
        conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES(?,?,?)",(profile,"public","Author"))
        conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,source_url,github_owner,github_repo,github_folder,github_ref) VALUES(?,?,?,?,?,?,?,?,?,?)",(artifact,profile,"skill","Remote","remote","https://github.com/owner/repo/tree/feature/review/docs","owner","repo","docs","feature/review")); conn.commit()
        class Response:
            command="GET"
            def __init__(self): self.wfile=io.BytesIO(); self.headers={}
            def send_response(self,status): self.status=status
            def send_header(self,*args): pass
            def end_headers(self): pass
        response=Response(); handle_route(response,conn,f"/artifacts/{artifact}"); body=response.wfile.getvalue()
        self.assertIn(b'data-has-reader-description="false"',body)
        self.assertIn(b'href="/artifacts/33333333-3333-4333-8333-333333333333?view=instructions"',body)
        self.assertNotIn(b"Human guide",body)
        read_docs.assert_not_called()
        self.assertNotIn(b"Fallback instructions",body)
        self.assertNotIn(b"Edited by Author",body)
        conn.close()

    @patch("server.listings.read_skill_file", return_value='---\nname: jimemo\ndescription: Keep notes.\n---\n\n# Skill\n\n[Guide](./guide.md)\n')
    def test_instruction_fragment_renders_exact_skill_and_relative_links(self, read_skill):
        import io
        from server.public_artifacts import handle_route
        conn=sqlite3.connect(":memory:"); conn.row_factory=sqlite3.Row; initialize_schema(conn)
        profile="11111111-1111-4111-8111-111111111111"; artifact="33333333-3333-4333-8333-333333333333"
        conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES(?,?,?)",(profile,"public","Author"))
        conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,description,source_url,github_owner,github_repo,github_folder,github_ref) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                     (artifact,profile,"skill","Jimemo","jimemo","Use it to keep notes.","https://github.com/ito-works/jimemo/blob/main/skill/SKILL.md","ito-works","jimemo","skill","main")); conn.commit()
        class Response:
            command="GET"
            def __init__(self): self.wfile=io.BytesIO(); self.headers={}; self.headers_out={}
            def send_response(self,status): self.status=status
            def send_header(self,key,value): self.headers_out[key]=value
            def end_headers(self): pass
        response=Response(); self.assertTrue(handle_route(response,conn,f"/artifacts/{artifact}","view=instructions"))
        body=response.wfile.getvalue()
        self.assertEqual(response.status,200)
        self.assertEqual(response.headers_out["Cache-Control"],"public, no-store")
        self.assertIn(b"Use it to keep notes.",body)
        self.assertIn(b'href="https://github.com/ito-works/jimemo/blob/main/skill/guide.md"',body)
        self.assertNotIn(b"name: jimemo",body)
        read_skill.assert_called_once_with("ito-works","jimemo","skill","main")
        conn.close()

    def test_permalink_renders_local_rich_text_and_removed_notice(self):
        import io
        from server.public_artifacts import handle_route
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        initialize_schema(conn)
        profile = "11111111-1111-4111-8111-111111111111"
        artifact = "22222222-2222-4222-8222-222222222222"
        conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES(?,?,?)", (profile,"public","Author"))
        body = {"root":{"type":"root","version":1,"children":[{"type":"paragraph","version":1,"children":[{"type":"text","version":1,"text":"Local instructions"}]}]}}
        conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,instructions) VALUES(?,?,?,?,?,?)",(artifact,profile,"bundle","Rebuild","rebuild",json.dumps(body)))
        conn.commit()
        class Response:
            command="GET"
            def __init__(self): self.headers={}; self.wfile=io.BytesIO(); self.status=None
            def send_response(self,status): self.status=status
            def send_header(self,*args): pass
            def end_headers(self): pass
        response=Response()
        self.assertTrue(handle_route(response,conn,f"/artifacts/{artifact}"))
        self.assertNotIn(b"Local instructions",response.wfile.getvalue())
        self.assertIn(b'href="/artifacts/22222222-2222-4222-8222-222222222222?view=instructions"',response.wfile.getvalue())
        instruction_response=Response(); handle_route(instruction_response,conn,f"/artifacts/{artifact}","view=instructions")
        self.assertIn(b"Local instructions",instruction_response.wfile.getvalue())
        self.assertNotIn(b"Fallback instructions",response.wfile.getvalue())
        self.assertNotIn(b"{\\\"root\\\"",response.wfile.getvalue())
        conn.execute("UPDATE artifacts SET deleted_at='now',instructions='' WHERE id=?",(artifact,)); conn.commit()
        removed=Response(); handle_route(removed,conn,f"/artifacts/{artifact}")
        self.assertIn(b"This artifact has been removed by its owner",removed.wfile.getvalue())
        conn.close()
