import json
import unittest

from server.content import read_content
from server.practices import _safe_link, validate_body


class RichContentTests(unittest.TestCase):
    def test_read_content_extracts_links_and_images_from_new_blocks(self):
        body = {"root": {"type": "root", "children": [
            {"type": "heading", "tag": "h1", "children": [{"type": "text", "text": "Start"}]},
            {"type": "quote", "children": [{"type": "text", "text": "Quoted"}]},
            {"type": "list", "listType": "bullet", "start": 1, "children": [
                {"type": "listitem", "value": 1, "children": [{"type": "text", "text": "See https://example.com/page."}]},
            ]},
            {"type": "code", "language": "python", "children": [{"type": "text", "text": "print('hello')"}]},
            {"type": "horizontalrule"},
            {"type": "image", "src": "https://example.com/image.png", "altText": "image"},
            {"type": "url-gallery", "removedUrls": ["https://example.com/page"]},
        ]}}

        content = read_content(body)

        self.assertIn("Start", content["text"])
        self.assertIn("Quoted", content["text"])
        self.assertIn("print('hello')", content["text"])
        self.assertEqual(content["source_urls"], ["https://example.com/page"])
        self.assertEqual(content["image_references"], ["https://example.com/image.png"])


    def test_new_rich_blocks_and_gallery_round_trip_validation(self):
        body = {"root": {"type": "root", "children": [
            {"type": "paragraph", "children": [{"type": "text", "text": "@Alex", "format": 63, "style": "font-size:100px"}]},
            {"type": "heading", "tag": "h2", "children": [{"type": "text", "text": "Title"}]},
            {"type": "quote", "children": [{"type": "text", "text": "Quote"}]},
            {"type": "list", "listType": "number", "start": 3, "children": [
                {"type": "listitem", "value": 3, "children": [{"type": "text", "text": "Item"}]},
            ]},
            {"type": "code", "language": "python", "theme": "", "children": [{"type": "text", "text": "print(1)"}]},
            {"type": "horizontalrule"},
            {"type": "url-gallery", "removedUrls": ["https://example.com"]},
            {"type": "image", "src": "https://example.com/image.png", "altText": "A"},
        ]}}

        serialized = validate_body(body, "Practice")
        restored = json.loads(serialized)

        by_type = {node["type"]: node for node in restored["root"]["children"]}
        mention = by_type["paragraph"]["children"][0]
        self.assertEqual(mention["text"], "@Alex")
        self.assertEqual(mention["format"], 31)
        self.assertEqual(mention["style"], "")
        self.assertEqual(by_type["list"]["start"], 3)
        self.assertEqual(by_type["code"]["language"], "python")
        self.assertEqual(by_type["url-gallery"]["removedUrls"], ["https://example.com"])

    def test_profile_mentions_allow_only_internal_profile_routes(self):
        profile_url = "/#/profile/123e4567-e89b-42d3-a456-426614174000"
        self.assertTrue(_safe_link(profile_url, mention=True))
        self.assertFalse(_safe_link("/#/admin", mention=True))
        self.assertFalse(_safe_link("javascript:alert(1)", mention=True))

    def test_inline_formatting_and_code_indentation_preserve_text(self):
        body = {"root": {"type": "root", "children": [
            {"type": "paragraph", "children": [
                {"type": "text", "text": "Hello "}, {"type": "text", "format": 1, "text": "world"},
            ]},
            {"type": "code", "children": [
                {"type": "tab"}, {"type": "text", "text": "one"},
                {"type": "linebreak"}, {"type": "text", "text": "two"},
            ]},
        ]}}
        self.assertEqual(read_content(body)["text"], "Hello world\n\tone\ntwo")

    def test_gallery_metadata_must_be_unique_and_at_the_root(self):
        gallery = {"type": "url-gallery", "removedUrls": []}
        paragraph = {"type": "paragraph", "children": [{"type": "text", "text": "draft"}]}
        for children in ([paragraph, gallery, gallery], [{**paragraph, "children": [*paragraph["children"], gallery]}]):
            with self.subTest(children=children), self.assertRaises(ValueError):
                validate_body({"root": {"type": "root", "children": children}}, "Practice")
