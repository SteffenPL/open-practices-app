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
        self.assertEqual(replacement_item["editor"]["display_name"],"Author")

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

class PublicArtifactRouteTests(unittest.TestCase):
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

    @patch("server.public_artifacts.read_public_documentation", return_value=("README.md", "# Human guide\n\nUse <care>fully."))
    def test_public_reader_uses_safe_upstream_human_documentation(self, _read_docs):
        import io
        from server.public_artifacts import handle_route
        conn=sqlite3.connect(":memory:"); conn.row_factory=sqlite3.Row; initialize_schema(conn)
        profile="11111111-1111-4111-8111-111111111111"; artifact="33333333-3333-4333-8333-333333333333"
        conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES(?,?,?)",(profile,"public","Author"))
        conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,source_url,github_owner,github_repo) VALUES(?,?,?,?,?,?,?,?)",(artifact,profile,"skill","Remote","remote","https://github.com/owner/repo","owner","repo")); conn.commit()
        class Response:
            command="GET"
            def __init__(self): self.wfile=io.BytesIO(); self.headers={}
            def send_response(self,status): self.status=status
            def send_header(self,*args): pass
            def end_headers(self): pass
        response=Response(); handle_route(response,conn,f"/artifacts/{artifact}"); body=response.wfile.getvalue()
        self.assertIn(b"Human guide",body); self.assertIn(b"&lt;care&gt;fully.",body)
        self.assertNotIn(b"Fallback instructions",body)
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
        self.assertIn(b"Local instructions",response.wfile.getvalue())
        self.assertNotIn(b"{\\\"root\\\"",response.wfile.getvalue())
        conn.execute("UPDATE artifacts SET deleted_at='now',instructions='' WHERE id=?",(artifact,)); conn.commit()
        removed=Response(); handle_route(removed,conn,f"/artifacts/{artifact}")
        self.assertIn(b"This artifact has been removed by its owner",removed.wfile.getvalue())
        conn.close()
