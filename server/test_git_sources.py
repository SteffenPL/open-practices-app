import io
import json
import sqlite3
import unittest
from unittest.mock import patch

from server.db import initialize_schema
from server.git_sources import handle_routes


class Handler:
    def __init__(self, method, payload=None):
        self.command = method
        self.payload = json.dumps(payload).encode() if payload is not None else b""
        self.rfile = io.BytesIO(self.payload)
        self.headers = {"Origin":"https://example.test", "Host":"example.test",
                        "X-Forwarded-Proto":"https", "Content-Length":str(len(self.payload))}
        self.response = None

    def send_response(self, status): self.response = (status,{})
    def send_header(self,*args): pass
    def end_headers(self): pass
    def send_json(self,status,data): self.response=(status,data)


def snapshot(sha, title="Review", repo_id="9"):
    return {"sourceUrl":"https://github.com/ada/tools", "repoId":repo_id, "branch":"main", "sha":sha,
            "manifest":False, "manifestKeys":[], "items":[
                {"key":"skill:skills/review", "kind":"skill", "path":"skills/review", "title":title,
                 "description":"Review changes", "readerDescription":"", "readerMarkdown":"Sensitive live source text",
                 "agents":[], "sourceUrl":f"https://github.com/ada/tools/blob/{sha}/skills/review/SKILL.md", "skills":[]}]}


class GitSourceServiceTests(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(":memory:")
        self.conn.row_factory=sqlite3.Row
        initialize_schema(self.conn)
        self.conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES('profile-1','subject-1','Author')")
        self.conn.execute("INSERT INTO github_account_claims(profile_id,github_user_id,github_login) VALUES('profile-1','42','ada')")
        self.conn.commit()

    def tearDown(self): self.conn.close()

    def post_connect(self, route="/api/git-sources"):
        handler=Handler("POST",{"sourceUrl":"https://github.com/ada/tools","previewSha":"a"*40,
            "selection":[{"key":"skill:skills/review","kind":"skill","path":"skills/review"}]})
        with patch("server.google_login.session_owner",return_value="subject-1"), patch(
                "server.git_source.inspect_repository",return_value=snapshot("a"*40)):
            handle_routes(handler,self.conn,route,{})
        return handler

    def test_verified_owner_can_connect_update_and_disconnect_without_persisting_human_source(self):
        created=self.post_connect()
        self.assertEqual(created.response[0],201,created.response)
        connection=created.response[1]
        artifact_id=connection["items"][0]["artifactId"]
        artifact=self.conn.execute("SELECT title,source_url,reader_description FROM artifacts WHERE id=?",(artifact_id,)).fetchone()
        self.assertEqual((artifact["title"],artifact["reader_description"]),("Review",""))
        self.assertNotIn("Sensitive live source text",str(dict(artifact)))
        with patch("server.google_login.session_owner",return_value="subject-1"), patch(
                "server.git_source.inspect_repository",return_value=snapshot("b"*40,"Review updates")):
            sync=Handler("POST")
            handle_routes(sync,self.conn,f"/api/git-sources/{connection['id']}/sync",{})
        self.assertEqual(sync.response[0],200,sync.response)
        self.assertEqual(sync.response[1]["items"][0]["artifactId"],artifact_id)
        updated=self.conn.execute("SELECT title,github_ref FROM artifacts WHERE id=?",(artifact_id,)).fetchone()
        self.assertEqual(updated["title"],"Review updates")
        disconnect=Handler("DELETE")
        with patch("server.google_login.session_owner",return_value="subject-1"):
            handle_routes(disconnect,self.conn,f"/api/git-sources/{connection['id']}",{})
        self.assertEqual(disconnect.response,(200,{"disconnected":True}))
        self.assertIsNone(self.conn.execute("SELECT 1 FROM git_source_items WHERE artifact_id=?",(artifact_id,)).fetchone())
        self.assertIsNotNone(self.conn.execute("SELECT 1 FROM artifacts WHERE id=?",(artifact_id,)).fetchone())

    def test_unverified_owner_and_changed_preview_are_rejected_without_connection(self):
        self.conn.execute("DELETE FROM github_account_claims WHERE profile_id='profile-1'")
        self.conn.commit()
        with patch("server.google_login.session_owner",return_value="subject-1"):
            handler=self.post_connect()
        self.assertEqual(handler.response[0],400)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM git_sources").fetchone()[0],0)

    def test_remove_publication_detaches_artifact_and_deletes_empty_connection(self):
        connection=self.post_connect().response[1]
        artifact_id=connection["items"][0]["artifactId"]
        handler=Handler("DELETE")
        with patch("server.google_login.session_owner",return_value="subject-1"):
            handle_routes(handler,self.conn,f"/api/git-sources/{connection['id']}/items/{artifact_id}",{})
        self.assertEqual(handler.response,(200,{"disconnected":True,"artifactId":artifact_id}))
        self.assertIsNone(self.conn.execute("SELECT 1 FROM git_sources WHERE id=?",(connection["id"],)).fetchone())
        self.assertIsNotNone(self.conn.execute("SELECT 1 FROM artifacts WHERE id=?",(artifact_id,)).fetchone())


if __name__ == "__main__":
    unittest.main()
