import unittest
from unittest.mock import Mock, patch

from server import preview


class PreviewMetadataTests(unittest.TestCase):
    def setUp(self):
        preview._cache.clear()
        preview._site_cache.clear()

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

    def test_site_url_requires_default_port_https_and_plain_hostname(self):
        self.assertEqual(preview._site_url("https://example.org/a?q=1"), ("example.org", "/a?q=1"))
        for url in ("http://example.org", "https://example.org:444", "https://u@example.org", "https://127.0.0.1"):
            self.assertIsNone(preview._site_url(url), url)

    @patch("server.preview._PinnedHTTPSConnection")
    @patch("server.preview._public_addresses", return_value=["93.184.216.34"])
    def test_site_metadata_extracts_open_graph_image_and_caches(self, _dns, connection):
        conn = connection.return_value
        response = Mock(status=200)
        response.getheader.side_effect = lambda name, default="": {"Content-Type": "text/html; charset=utf-8"}.get(name, default)
        response.read1.side_effect = [b'<meta property="og:image" content="/assets/card.png"><meta property="og:title" content="A site">', b""]
        conn.sock = Mock()
        conn.getresponse.return_value = response
        expected = {"image": "https://example.org/assets/card.png", "title": "A site"}
        self.assertEqual(preview.site_metadata("https://example.org/path"), expected)
        self.assertEqual(preview.site_metadata("https://example.org/path"), expected)
        connection.assert_called_once_with("example.org", "93.184.216.34")
        conn.request.assert_called_once()

    @patch("server.preview.socket.getaddrinfo")
    def test_private_dns_answer_is_rejected(self, lookup):
        lookup.return_value = [(2, 1, 6, "", ("127.0.0.1", 443))]
        self.assertIsNone(preview.site_metadata("https://example.org"))

    @patch("server.preview._PinnedHTTPSConnection")
    @patch("server.preview._public_addresses", return_value=["93.184.216.34"])
    def test_oversized_document_still_uses_metadata_in_bounded_prefix(self, _dns, connection):
        conn = connection.return_value
        response = Mock(status=200)
        response.getheader.side_effect = lambda name, default="": {"Content-Type": "text/html"}.get(name, default)
        payload = b'<meta property="og:image" content="/card.png">' + b" " * preview._MAX_RESPONSE
        response.read1.side_effect = [payload[index:index + 4096] for index in range(0, preview._MAX_RESPONSE, 4096)]
        conn.sock = Mock()
        conn.getresponse.return_value = response
        self.assertEqual(preview.site_metadata("https://example.org/page"), {"image": "https://example.org/card.png"})
        self.assertEqual(response.read1.call_count, preview._MAX_RESPONSE // 4096)

    @patch("server.preview._PinnedHTTPSConnection")
    @patch("server.preview._public_addresses", return_value=["93.184.216.34"])
    def test_private_declared_image_is_discarded(self, _dns, connection):
        conn = connection.return_value
        response = Mock(status=200)
        response.getheader.side_effect = lambda name, default="": {"Content-Type": "text/html"}.get(name, default)
        response.read1.side_effect = [b'<meta property="og:image" content="https://127.0.0.1/private.png">', b""]
        conn.sock = Mock()
        conn.getresponse.return_value = response
        self.assertIsNone(preview.site_metadata("https://example.org/page"))

    @patch("server.preview._PinnedHTTPSConnection")
    @patch("server.preview._public_addresses", return_value=["93.184.216.34"])
    def test_extensionless_image_response_is_used_without_body_read(self, _dns, connection):
        conn = connection.return_value
        response = Mock(status=200)
        response.getheader.side_effect = lambda name, default="": {"Content-Type": "image/png"}.get(name, default)
        conn.getresponse.return_value = response
        self.assertEqual(preview.site_metadata("https://example.org/card"), {"image": "https://example.org/card"})
        response.read1.assert_not_called()

    def test_nonpublic_and_transition_addresses_are_rejected(self):
        for address in ("224.0.0.1", "2002:0808:0808::1", "2001::1", "::ffff:8.8.8.8"):
            with self.subTest(address=address), patch("server.preview.socket.getaddrinfo", return_value=[(2, 1, 6, "", (address, 443))]):
                with self.assertRaises(ValueError):
                    preview._public_addresses("example.org")

    @patch("server.preview.github_metadata", return_value={"title": "acme/tool"})
    @patch("server.preview.site_metadata", return_value={"image": "https://example.org/card.png"})
    def test_route_combines_github_and_site_metadata(self, _site, _github):
        handler = Mock(command="GET")
        preview.handle_routes(handler, "/api/preview", {"url": ["https://github.com/acme/tool"]})
        self.assertEqual(handler.send_json.call_args.args, (200, {"title": "acme/tool", "image": "https://example.org/card.png"}))


if __name__ == "__main__":
    unittest.main()
