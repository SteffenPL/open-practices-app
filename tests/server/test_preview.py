import unittest
from unittest.mock import Mock, patch

from server import preview


class PreviewMetadataTests(unittest.TestCase):
    def setUp(self):
        preview._cache.clear()

    def test_only_https_github_repository_paths_are_supported(self):
        self.assertEqual(preview._github_repo("https://github.com/acme/tool/tree/main/docs"), ("acme", "tool"))
        for url in (
            "http://github.com/acme/tool",
            "https://github.com.evil.test/acme/tool",
            "https://user@github.com/acme/tool",
            "https://github.com/acme",
            "https://example.com/acme/tool",
        ):
            self.assertIsNone(preview._github_repo(url), url)

    @patch("server.preview.build_opener")
    def test_github_metadata_is_cached_and_response_is_reduced(self, opener):
        response = Mock()
        response.status = 200
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = b'{"full_name":"acme/tool","description":"A tool","secret":"ignored"}'
        opener.return_value.open.return_value = response
        url = "https://github.com/acme/tool"
        self.assertEqual(preview.github_metadata(url), {"title": "acme/tool", "description": "A tool"})
        self.assertEqual(preview.github_metadata(url), {"title": "acme/tool", "description": "A tool"})
        opener.assert_called_once()
        self.assertEqual(opener.return_value.open.call_args.kwargs["timeout"], 2)

    @patch("server.preview.build_opener")
    def test_fetch_failures_return_no_metadata(self, opener):
        opener.return_value.open.side_effect = TimeoutError("offline")
        self.assertIsNone(preview.github_metadata("https://github.com/acme/tool"))


if __name__ == "__main__":
    unittest.main()
