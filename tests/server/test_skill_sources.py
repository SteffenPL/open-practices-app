import unittest
from unittest.mock import patch

from server.listings import parse_github_source, read_skill_file, verify_public_source
from server.skill_sources import discover_skills


class SkillSourceTests(unittest.TestCase):
    @patch("server.skill_sources._read_raw", return_value='---\nname: "review"\ndescription: >-\n  Reviews changes\n---\nDo the review.')
    @patch("server.listings._github_json")
    @patch("server.listings.verify_public_source")
    def test_repository_discovery_returns_exact_blob_and_frontmatter(self, verify, github, read_raw):
        verify.return_value = ("owner", "repo", "", "", "https://github.com/owner/repo")
        github.side_effect = [
            {"default_branch": "main"},
            {"tree": [{"type": "blob", "path": "skills/review/SKILL.md"}]},
        ]
        candidates = discover_skills("https://github.com/owner/repo")
        self.assertEqual(candidates, [{
            "sourceUrl": "https://github.com/owner/repo/blob/main/skills/review/SKILL.md",
            "title": "review",
            "description": "Reviews changes",
            "instructionsMarkdown": '---\nname: "review"\ndescription: >-\n  Reviews changes\n---\nDo the review.',
        }])
        read_raw.assert_called_once_with("owner", "repo", "main", "skills/review/SKILL.md")

    @patch("server.listings._github_json")
    @patch("server.listings.verify_public_source")
    def test_large_truncated_repository_fails_with_folder_guidance(self, verify, github):
        verify.return_value = ("owner", "repo", "", "main", "https://github.com/owner/repo")
        github.side_effect = [{"default_branch": "main"}, {"tree": [], "truncated": True}]
        with self.assertRaisesRegex(ValueError, "too large to scan"):
            discover_skills("https://github.com/owner/repo")

    def test_verified_skill_directory_uses_file_url_only_if_present(self):
        source = parse_github_source("https://github.com/owner/repo/tree/dev/tools")
        with patch("server.listings._github_json", return_value=[{"type": "file", "name": "SKILL.md"}]):
            self.assertEqual(verify_public_source(source, prefer_skill_file=True)[4],
                             "https://github.com/owner/repo/blob/dev/tools/SKILL.md")
            self.assertEqual(verify_public_source(source), source)
        with patch("server.listings._github_json", return_value=[{"type": "dir", "name": "SKILL.md"}]):
            self.assertEqual(verify_public_source(source, prefer_skill_file=True), source)

    def test_skill_file_urls_are_verified_as_files(self):
        parsed = parse_github_source("https://github.com/owner/repo/blob/main/skill/SKILL.md")
        with patch("server.listings._github_json", return_value={"type": "file"}) as github:
            self.assertEqual(verify_public_source(parsed), parsed)
        github.assert_called_once_with("/repos/owner/repo/contents/skill/SKILL.md?ref=main")

    def test_publish_skill_blob_on_branch_containing_slash(self):
        from server.listings import SourceVerificationError
        url = "https://github.com/owner/repo/blob/feature/review/tools/SKILL.md"
        missing = SourceVerificationError("That repository or folder is missing or not publicly accessible.")
        with patch("server.listings._github_json", side_effect=[missing, {"type": "file"}]):
            verified = verify_public_source(parse_github_source(url))
        self.assertEqual(verified, ("owner", "repo", "tools", "feature/review", url))

    def test_root_and_nested_skills_are_both_discovered(self):
        tree = {"tree": [{"type": "blob", "path": "SKILL.md"}, {"type": "blob", "path": "other/SKILL.md"}]}
        with patch("server.listings._github_json", side_effect=[{"default_branch": "trunk"}, tree]), \
             patch("server.skill_sources._read_raw", return_value="Instructions"):
            found = discover_skills("github.com/owner/repo")
        self.assertEqual([item["sourceUrl"] for item in found], [
            "https://github.com/owner/repo/blob/trunk/SKILL.md",
            "https://github.com/owner/repo/blob/trunk/other/SKILL.md",
        ])

    def test_read_skill_file_does_not_truncate_at_100kb(self):
        text = "x" * 120_000
        with patch("server.skill_sources._read_raw", return_value=text):
            self.assertEqual(read_skill_file("owner", "repo", "skill", "main"), text)


if __name__ == "__main__":
    unittest.main()
