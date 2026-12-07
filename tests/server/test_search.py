import sqlite3
import unittest
from unittest.mock import patch

from server.db import initialize_schema
from server.api import handle_api
from server.listings import add_listing
from server.practices import create_practice, create_reply, delete_contribution
from server.search import search_destination


def body(*nodes):
    return {"root": {"type": "root", "children": list(nodes)}}


def text(value):
    return {"type": "paragraph", "children": [{"type": "text", "text": value}]}


def link(url):
    return {"type": "paragraph", "children": [{"type": "link", "url": url, "children": [{"type": "text", "text": "tool"}]}]}


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        initialize_schema(self.conn)
        self.conn.execute("INSERT INTO profiles(id, google_subject, display_name) VALUES ('profile-1', 'subject-1', 'Contributor')")
        self.conn.commit()
        self.profile = {"id": "profile-1"}

    def tearDown(self):
        self.conn.close()

    def test_search_matches_inline_links_preview_cards_and_plain_urls_by_destination(self):
        base = "https://github.com/Owner/repo/tree/main/tools/alpha"
        practice = create_practice(self.conn, self.profile, body(
            link("https://GITHUB.com/Owner/repo/tree/main/tools/alpha"),
            {"type": "url-preview", "url": "https://github.com/owner/repo/tree/main/tools/alpha", "title": "Repository tool"},
            text("Also see https://github.com/owner/repo/tree/main/tools/alpha."),
        ))
        create_practice(self.conn, self.profile, body(link("https://github.com/owner/repo/tree/main/tools/beta")))
        results = search_destination(self.conn, "https://github.com/Owner/repo/tree/main/tools/alpha")
        self.assertEqual([item["id"] for item in results["practices"]], [practice["id"]])

    def test_paths_separate_tools_and_search_includes_replies_and_folder_listings(self):
        parent = create_practice(self.conn, self.profile, body(text("A discussion")))
        reply = create_reply(self.conn, self.profile, parent["id"], body(link("https://github.com/owner/repo/tree/main/tools/alpha")))
        listing = add_listing(self.conn, "profile-1", "skill", "https://github.com/owner/repo/tree/main/tools/alpha")

        results = search_destination(self.conn, "https://github.com/owner/repo/tree/main/tools/alpha")
        self.assertEqual(results["practices"], [])
        self.assertEqual([item["id"] for item in results["replies"]], [reply["id"]])
        self.assertEqual(results["replies"][0]["permalink"], f"/#/practices/{parent['id']}?reply={reply['id']}")
        self.assertEqual([item["id"] for item in results["listings"]], [listing["id"]])
        self.assertEqual(results["listings"][0]["githubFolder"], "tools/alpha")
        self.assertEqual(search_destination(self.conn, "https://github.com/owner/repo/tree/main/tools/beta")["listings"], [])

    def test_search_results_keep_bot_author_and_current_listing_identity(self):
        self.conn.execute("INSERT INTO bots(id, owner_profile_id, name, picture_url, is_default, created_at) VALUES ('bot-1', 'profile-1', 'Search bot', 'https://example.test/bot.png', 0, 'now')")
        actor = {"actor_type": "bot", "bot_id": "bot-1"}
        url = "https://github.com/owner/repo"
        practice = create_practice(self.conn, self.profile, body(link(url)), actor=actor)
        reply = create_reply(self.conn, self.profile, practice["id"], body(link(url)), actor=actor)
        listing = add_listing(self.conn, "profile-1", "skill", url, actor=actor)
        results = search_destination(self.conn, url)
        self.assertEqual(results["practices"][0]["author"]["display_name"], "Search bot")
        self.assertTrue(results["practices"][0]["author"]["is_bot"])
        self.assertEqual(results["replies"][0]["author"]["bot_id"], "bot-1")
        self.assertEqual(results["listings"][0]["id"], listing["id"])
        self.assertEqual(results["listings"][0]["author"]["picture_url"], "https://example.test/bot.png")

    def test_migrated_search_uses_current_artifact_and_omits_removed_artifact(self):
        old=add_listing(self.conn,"profile-1","skill","https://github.com/owner/old","Old")
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,source_url,github_owner,github_repo) VALUES(?,?,?,?,?,?,?,?)",
                          (old["id"],"profile-1","skill","Current","current","https://github.com/owner/new","owner","new"))
        self.conn.commit()
        self.assertEqual(search_destination(self.conn,"https://github.com/owner/old")["listings"],[])
        current=search_destination(self.conn,"https://github.com/owner/new")["listings"]
        self.assertEqual([(item["id"],item["title"]) for item in current],[(old["id"],"Current")])
        self.conn.execute("UPDATE artifacts SET deleted_at='now' WHERE id=?",(old["id"],)); self.conn.commit()
        self.assertEqual(search_destination(self.conn,"https://github.com/owner/new")["listings"],[])

    def test_deleted_practices_and_replies_are_excluded(self):
        practice = create_practice(self.conn, self.profile, body(link("https://example.com/offline")))
        reply = create_reply(self.conn, self.profile, practice["id"], body(link("https://example.com/offline")))
        delete_contribution(self.conn, "practice", practice["id"], "profile-1")
        self.assertEqual(search_destination(self.conn, "https://example.com/offline")["replies"], [])
        delete_contribution(self.conn, "reply", reply["id"], "profile-1")
        results = search_destination(self.conn, "https://example.com/offline")
        self.assertEqual(results, {"practices": [], "replies": [], "listings": []})

    def test_unavailable_destination_needs_no_network_lookup(self):
        with patch("server.listings.urlopen", side_effect=AssertionError("publishing and search must not fetch destinations")):
            practice = create_practice(self.conn, self.profile, body(link("https://unavailable.invalid/tool")))
            results = search_destination(self.conn, "https://unavailable.invalid/tool")
        self.assertEqual([item["id"] for item in results["practices"]], [practice["id"]])

    def test_invalid_search_url_is_rejected_without_url_lookup(self):
        with self.assertRaises(ValueError):
            search_destination(self.conn, "javascript:alert(1)")

    def test_public_api_search_route_returns_results(self):
        practice = create_practice(self.conn, self.profile, body(link("https://offline.invalid/tool")))

        class Handler:
            command = "GET"
            headers = {}
            response = None
            def send_json(self, status, data): self.response = status, data

        handler = Handler()
        with patch("server.api.get_db", return_value=self.conn):
            self.assertTrue(handle_api(handler, "/api/search", "url=https%3A%2F%2Foffline.invalid%2Ftool"))
        self.assertEqual(handler.response[0], 200)
        self.assertEqual([item["id"] for item in handler.response[1]["practices"]], [practice["id"]])


if __name__ == "__main__":
    unittest.main()
