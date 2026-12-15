import unittest
from unittest.mock import patch

from server import git_source


SHA = "a" * 40


class GitSourceTests(unittest.TestCase):
    def setUp(self):
        self.requests = []

        def github(path):
            self.requests.append(path)
            if path == "/repos/ada/tools":
                return {"id": 4, "private": False, "name": "tools", "default_branch": "main",
                        "owner": {"id": 42, "login": "ada"}}
            if path == "/repos/ada/tools/commits/main":
                return {"sha": SHA}
            if path == f"/repos/ada/tools/git/trees/{SHA}?recursive=1":
                return {"truncated": False, "tree": [
                    {"path": "skills/review/SKILL.md", "type": "blob"},
                    {"path": "skills/review/open-practices.md", "type": "blob"},
                    {"path": "bundle/README.md", "type": "blob"},
                    {"path": "open-practices.yml", "type": "blob"},
                ]}
            raise AssertionError(path)

        self.github = github

    def inspect(self, **kwargs):
        with patch.object(git_source, "_github_json", side_effect=self.github), patch.object(
            git_source, "_read_raw", side_effect=lambda owner, repo, ref, path: {
                "open-practices.yml": "artifacts:\n  toolkit:\n    kind: bundle\n    path: bundle\n    skills: [unlisted-skill, https://github.com/elsewhere/skill]\n",
                "skills/review/SKILL.md": "---\nname: review\ndescription: >-\n  Review changes\n  before merging\n---\nInstructions",
                "skills/review/open-practices.md": "---\nopen_practices:\n  title: Review together\n  reader_description: Pair-review workflow\n  agents: [codex]\n---\nHuman article body",
                "bundle/README.md": "---\ntitle: Ignore arbitrary top-level keys\n---\nBundle README",
            }.get(path)
        ):
            return git_source.inspect_repository("https://github.com/ada/tools", "42", **kwargs)

    def test_preview_discovers_skills_and_manifest_bundle_with_optional_refs(self):
        result = self.inspect()
        self.assertEqual(result["repoId"], "4")
        self.assertEqual(result["sha"], SHA)
        skill = next(item for item in result["items"] if item["kind"] == "skill")
        self.assertEqual(skill["title"], "Review together")
        self.assertEqual(skill["description"], "Review changes before merging")
        self.assertEqual(skill["readerDescription"], "Pair-review workflow")
        self.assertEqual(skill["skills"], [])
        self.assertIn(f"/blob/{SHA}/skills/review/SKILL.md", skill["sourceUrl"])
        bundle = next(item for item in result["items"] if item["key"] == "toolkit")
        self.assertEqual(bundle["skills"], ["unlisted-skill", "https://github.com/elsewhere/skill"])
        self.assertEqual(bundle["title"], "Bundle")
        self.assertEqual(bundle["readerDescription"], "")

    def test_selection_keeps_only_selected_items_and_resolves_manifest_moves(self):
        def github(path):
            if path == "/repos/ada/tools":
                return {"id": 4, "private": False, "name": "tools", "default_branch": "main", "owner": {"id": 42, "login": "ada"}}
            if path == "/repos/ada/tools/commits/main":
                return {"sha": SHA}
            if path == f"/repos/ada/tools/git/trees/{SHA}?recursive=1":
                return {"truncated": False, "tree": [{"path": "bundle/README.md", "type": "blob"}, {"path": "open-practices.yml", "type": "blob"}]}
            raise AssertionError(path)
        self.github = github
        result = self.inspect(selection=[{"key": "toolkit", "kind": "bundle", "path": "old"}])
        self.assertEqual([item["key"] for item in result["items"]], ["toolkit"])
        self.assertEqual(result["items"][0]["path"], "bundle")

    def test_ownership_and_unchanged_revision_are_checked_before_tree_read(self):
        with self.assertRaisesRegex(ValueError, "does not own"):
            self.inspect_for_id("99")
        self.assertIsNone(self.inspect(previous_sha=SHA))
        self.assertFalse(any("git/trees" in path for path in self.requests))

    def test_frontmatter_supports_windows_line_endings_and_root_manifest_path(self):
        metadata, body = git_source.strip_frontmatter("---\r\nname: test\r\n---\r\nBody")
        self.assertEqual(metadata["name"], "test")
        self.assertEqual(body, "Body")
        self.assertEqual(git_source._safe_path("."), "")

    def test_manifest_skill_missing_file_is_an_error(self):
        def github(path):
            if path == "/repos/ada/tools":
                return {"id": 4, "private": False, "name": "tools", "default_branch": "main", "owner": {"id": 42, "login": "ada"}}
            if path == "/repos/ada/tools/commits/main":
                return {"sha": SHA}
            if path == f"/repos/ada/tools/git/trees/{SHA}?recursive=1":
                return {"truncated": False, "tree": [{"path": "open-practices.yml", "type": "blob"}, {"path": "some-other-file", "type": "blob"}]}
            raise AssertionError(path)
        with patch.object(git_source, "_github_json", side_effect=github), patch.object(
            git_source, "_read_raw", return_value="artifacts:\n  skill:\n    kind: skill\n    path: skill\n"
        ):
            with self.assertRaisesRegex(ValueError, "no longer has a SKILL.md"):
                git_source.inspect_repository("https://github.com/ada/tools", "42")

    def test_folder_url_resolves_slash_bearing_branch(self):
        def github(path):
            if path == "/repos/ada/tools":
                return {"id": 4, "private": False, "name": "tools", "default_branch": "main", "owner": {"id": 42, "login": "ada"}}
            if path == "/repos/ada/tools/commits/topic":
                return {"sha": "b" * 40}
            if path == "/repos/ada/tools/git/trees/" + "b" * 40 + "?recursive=1":
                return {"truncated": False, "tree": [{"path": "other/SKILL.md", "type": "blob"}]}
            if path == "/repos/ada/tools/commits/topic%2Ffeature":
                return {"sha": SHA}
            if path == f"/repos/ada/tools/git/trees/{SHA}?recursive=1":
                return {"truncated": False, "tree": [{"path": "skills/team/SKILL.md", "type": "blob"}]}
            raise AssertionError(path)
        with patch.object(git_source, "_github_json", side_effect=github), patch.object(
            git_source, "_read_raw", return_value="---\nname: Team\n---\nDo work"
        ):
            result = git_source.inspect_repository("https://github.com/ada/tools/tree/topic/feature/skills/team", "42")
        self.assertEqual(result["branch"], "topic/feature")
        skill = next(item for item in result["items"] if item["kind"] == "skill")
        self.assertEqual(skill["path"], "skills/team")
        self.assertIn(f"/blob/{SHA}/skills/team/SKILL.md", skill["sourceUrl"])

    def test_preview_generated_keys_do_not_collide_with_manifest_keys(self):
        def github(path):
            if path == "/repos/ada/tools":
                return {"id": 4, "private": False, "name": "tools", "default_branch": "main", "owner": {"id": 42, "login": "ada"}}
            if path == "/repos/ada/tools/commits/main":
                return {"sha": SHA}
            if path == f"/repos/ada/tools/git/trees/{SHA}?recursive=1":
                return {"truncated": False, "tree": [{"path": "SKILL.md", "type": "blob"}, {"path": "open-practices.yml", "type": "blob"}]}
            raise AssertionError(path)
        with patch.object(git_source, "_github_json", side_effect=github), patch.object(
            git_source, "_read_raw", return_value="artifacts:\n  skill:root:\n    kind: bundle\n    path: .\n"
        ):
            result = git_source.inspect_repository("https://github.com/ada/tools", "42")
        keys = [item["key"] for item in result["items"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn("skill:root", keys)
        self.assertIn("skill:root#2", keys)

    def test_preview_keeps_root_bundle_when_manifest_is_invalid_and_skill_count_is_high(self):
        paths = [{"path": "open-practices.yml", "type": "blob"}]
        paths.extend({"path": f"skills/s{index:03}/SKILL.md", "type": "blob"} for index in range(101))
        def github(path):
            if path == "/repos/ada/tools":
                return {"id": 4, "private": False, "name": "tools", "default_branch": "main", "owner": {"id": 42, "login": "ada"}}
            if path == "/repos/ada/tools/commits/main":
                return {"sha": SHA}
            if path == f"/repos/ada/tools/git/trees/{SHA}?recursive=1":
                return {"truncated": False, "tree": paths}
            raise AssertionError(path)
        with patch.object(git_source, "_github_json", side_effect=github), patch.object(
            git_source, "_read_raw", return_value="not: [valid"
        ):
            result = git_source.inspect_repository("https://github.com/ada/tools", "42")
        self.assertEqual(result["items"][0]["kind"], "bundle")
        self.assertEqual(result["items"][0]["path"], "")
        self.assertTrue(any("first 50 Skills" in warning for warning in result["warnings"]))
        self.assertTrue(any("manifest was ignored" in warning for warning in result["warnings"]))

    def test_preview_keeps_bundle_when_skill_files_are_slow(self):
        def github(path):
            if path == "/repos/ada/tools":
                return {"id": 4, "private": False, "name": "tools", "default_branch": "main", "owner": {"id": 42, "login": "ada"}}
            if path == "/repos/ada/tools/commits/main":
                return {"sha": SHA}
            if path == f"/repos/ada/tools/git/trees/{SHA}?recursive=1":
                return {"truncated": False, "tree": [{"path": "skills/slow/SKILL.md", "type": "blob"}]}
            raise AssertionError(path)
        with patch.object(git_source, "_github_json", side_effect=github), patch.object(
            git_source, "_read_raw", side_effect=ValueError("GitHub could not read this Skill right now. Retry in a moment.")
        ):
            result = git_source.inspect_repository("https://github.com/ada/tools", "42")
        self.assertEqual(result["items"][0]["kind"], "bundle")
        self.assertTrue(any("Preview details were skipped" in warning for warning in result["warnings"]))

    def test_connect_does_not_publish_skill_if_raw_file_is_missing(self):
        def github(path):
            if path == "/repos/ada/tools":
                return {"id": 4, "private": False, "name": "tools", "default_branch": "main", "owner": {"id": 42, "login": "ada"}}
            if path == "/repos/ada/tools/commits/main":
                return {"sha": SHA}
            if path == f"/repos/ada/tools/git/trees/{SHA}?recursive=1":
                return {"truncated": False, "tree": [{"path": "skills/review/SKILL.md", "type": "blob"}]}
            raise AssertionError(path)
        with patch.object(git_source, "_github_json", side_effect=github), patch.object(
            git_source, "_read_raw", return_value=None
        ):
            with self.assertRaisesRegex(ValueError, "could not be read"):
                git_source.inspect_repository("https://github.com/ada/tools", "42", selection=[{"key": "review", "kind": "skill", "path": "skills/review"}])

    def inspect_for_id(self, github_id):
        with patch.object(git_source, "_github_json", side_effect=self.github):
            return git_source.inspect_repository("https://github.com/ada/tools", github_id)


if __name__ == "__main__":
    unittest.main()
