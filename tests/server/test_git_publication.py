import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from server.db import initialize_schema


class Handler:
    def __init__(self, method, payload=None):
        self.command = method
        self.payload = json.dumps(payload).encode() if payload is not None else b""
        self.rfile = io.BytesIO(self.payload)
        self.headers = {"Origin": "https://example.test", "Host": "example.test",
                        "X-Forwarded-Proto": "https", "Content-Length": str(len(self.payload))}
        self.response = None

    def send_response(self, status):
        self.response = status, {}

    def send_header(self, *_):
        pass

    def end_headers(self):
        pass

    def send_json(self, status, data):
        self.response = status, data


class GitPublicationApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = str(Path(self.temp.name) / "git-publication.sqlite")
        conn = sqlite3.connect(self.database)
        conn.row_factory = sqlite3.Row
        initialize_schema(conn)
        conn.execute("INSERT INTO profiles(id,google_subject,display_name) VALUES('profile-1','subject-1','Author')")
        conn.execute("INSERT INTO github_account_claims(profile_id,github_user_id,github_login,verified_at) VALUES('profile-1','42','ada','now')")
        conn.commit()
        conn.close()
        self.current_sha = "a" * 40
        self.revisions = {
            "a" * 40: {
                "files": {
                    "apm.yml": "name: release-kit\nskills:\n  - skills/review\n",
                    "README.md": "---\nopen_practices:\n  title: Release kit\n  reader_description: A setup for releases\n---\nInstall the bundle with APM.",
                    "open-practices.yml": "artifacts:\n  setup:\n    kind: bundle\n    path: .\n    skills: [review, https://example.com/external-skill]\n  review:\n    kind: skill\n    path: skills/review\n",
                    "skills/review/SKILL.md": "---\nname: Review\ndescription: Review a proposed change.\n---\nRead the patch and report risks.",
                },
                "paths": ["apm.yml", "README.md", "open-practices.yml", "skills/review/SKILL.md"],
            },
            "b" * 40: {
                "files": {
                    "apm.yml": "name: release-kit\nskills:\n  - skills/review\n",
                    "bundles/setup/apm.yml": "name: release-kit\nskills:\n  - skills/review\n  - skills/writing\n",
                    "bundles/setup/README.md": "---\nopen_practices:\n  title: Release kit v2\n---\nInstall the moved bundle.",
                    "open-practices.yml": "artifacts:\n  setup:\n    kind: bundle\n    path: bundles/setup\n    skills: [review, writing, https://example.com/external-skill]\n  review:\n    kind: skill\n    path: skills/review\n  writing:\n    kind: skill\n    path: skills/writing\n",
                    "skills/review/SKILL.md": "---\nname: Review\ndescription: Review a proposed change.\n---\nRead the patch and report risks.",
                    "skills/writing/SKILL.md": "---\nname: Writing\ndescription: Improve technical writing.\n---\nEdit the document for clarity.",
                },
                "paths": ["apm.yml", "bundles/setup/apm.yml", "bundles/setup/README.md", "open-practices.yml",
                          "skills/review/SKILL.md", "skills/writing/SKILL.md"],
            },
        }

    def tearDown(self):
        self.temp.cleanup()

    def _db(self):
        conn = sqlite3.connect(self.database)
        conn.row_factory = sqlite3.Row
        return conn

    def _github_json(self, path):
        if path == "/repos/ada/tools":
            return {"id": 123, "name": "tools", "private": False, "default_branch": "main",
                    "owner": {"id": 42, "login": "ada"}}
        if path == "/repos/ada/tools/commits/main":
            return {"sha": self.current_sha}
        prefix = f"/repos/ada/tools/git/trees/{self.current_sha}?recursive=1"
        if path == prefix:
            return {"truncated": False, "tree": [{"path": file, "type": "blob"}
                                                   for file in self.revisions[self.current_sha]["paths"]]}
        raise AssertionError(f"Unexpected GitHub API request {path}")

    def _read_raw(self, owner, repo, ref, path):
        self.assertEqual((owner, repo), ("ada", "tools"))
        return self.revisions.get(ref, {}).get("files", {}).get(path)

    def _request(self, method, path, payload=None, query=""):
        from server.api import handle_api
        handler = Handler(method, payload)
        self.assertTrue(handle_api(handler, path, query))
        self.assertIsNotNone(handler.response)
        return handler.response

    def test_preview_connect_move_add_sync_and_protect_managed_artifacts(self):
        from server.api import handle_api

        with patch("server.api.get_db", side_effect=self._db), \
             patch("server.google_login.session_owner", return_value="subject-1"), \
             patch("server.git_source._github_json", side_effect=self._github_json), \
             patch("server.git_source._read_raw", side_effect=self._read_raw):
            preview_handler = Handler("POST", {"sourceUrl": "https://github.com/ada/tools"})
            self.assertTrue(handle_api(preview_handler, "/api/git-sources/preview"))
            self.assertEqual(preview_handler.response[0], 200)
            preview = preview_handler.response[1]
            setup = next(item for item in preview["items"] if item["key"] == "setup")
            review = next(item for item in preview["items"] if item["key"] == "review")
            self.assertEqual(setup["path"], "")

            connect_handler = Handler("POST", {
                "sourceUrl": "https://github.com/ada/tools",
                "selection": [{"key": setup["key"], "kind": setup["kind"], "path": setup["path"]},
                              {"key": review["key"], "kind": review["kind"], "path": review["path"]}],
                "previewSha": preview["sha"], "autoPublish": True,
            })
            self.assertTrue(handle_api(connect_handler, "/api/git-sources"))
            self.assertEqual(connect_handler.response[0], 201, connect_handler.response)
            connection = connect_handler.response[1]
            source_id = connection["id"]
            original = {item["key"]: item["artifactId"] for item in connection["items"]}
            self.assertEqual(set(original), {"setup", "review"})

            self.current_sha = "b" * 40
            sync_status, synced = self._request("POST", f"/api/git-sources/{source_id}/sync", {})
            self.assertEqual(sync_status, 200, synced)
            synced_items = {item["key"]: item["artifactId"] for item in synced["items"]}
            self.assertEqual(synced_items["setup"], original["setup"])
            self.assertEqual(synced_items["review"], original["review"])
            self.assertIn("writing", synced_items)
            self.assertEqual(synced["sha"], self.current_sha)

            detail_status, detail = self._request("GET", f"/api/artifacts/{original['setup']}", query="detail=1")
            self.assertEqual(detail_status, 200)
            included = detail["item"]["includedSkills"]
            urls = [item["url"] for item in included]
            self.assertIn(f"/artifacts/{original['review']}", urls)
            self.assertIn(f"/artifacts/{synced_items['writing']}", urls)
            self.assertIn("https://example.com/external-skill", urls)

            patch_status, _ = self._request("PATCH", f"/api/artifacts/{original['setup']}", {
                "category": "bundle", "title": "Manual edit", "sourceUrl": "https://github.com/ada/tools",
            })
            self.assertEqual(patch_status, 404)
            legacy_delete_status, _ = self._request("DELETE", f"/api/listings/{original['setup']}")
            self.assertEqual(legacy_delete_status, 404)


if __name__ == "__main__":
    unittest.main()
