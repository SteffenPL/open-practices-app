import sqlite3
import unittest
from unittest.mock import patch
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from server.db import initialize_schema
from server.groups import choose_primary, group_members, link_profiles, member_ids, primary_id, unlink_profile
from server.listings import add_listing, list_profile_listings
from server.reactions import decorate_practices, list_used, set_reaction
from server.profiles import ensure_profile
from server.profiles import list_profile_activity, list_profile_practices
from server.api import _profile_for, _profile_for_actor


class GroupTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        initialize_schema(self.conn)
        self.a = ensure_profile(self.conn, "a")
        self.b = ensure_profile(self.conn, "b")
        self.c = ensure_profile(self.conn, "c")

    def tearDown(self):
        self.conn.close()

    def test_link_switch_and_unlink_preserve_original_membership(self):
        link_profiles(self.conn, self.a["id"], self.b["id"])
        self.assertEqual(member_ids(self.conn, self.b["id"]), sorted([self.a["id"], self.b["id"]]))
        self.assertEqual(primary_id(self.conn, self.b["id"]), self.a["id"])
        choose_primary(self.conn, self.a["id"], self.b["id"])
        self.assertEqual(primary_id(self.conn, self.a["id"]), self.b["id"])
        remaining = unlink_profile(self.conn, self.a["id"], self.a["id"])
        self.assertEqual(remaining, [self.b["id"]])
        self.assertEqual(member_ids(self.conn, self.a["id"]), [self.a["id"]])
        self.assertEqual(member_ids(self.conn, self.b["id"]), [self.b["id"]])

    def test_human_sessions_use_primary_while_bearer_actors_keep_original_owner(self):
        link_profiles(self.conn, self.a["id"], self.b["id"])
        class Handler:
            headers = {}
        with patch("server.google_login.session_owner", return_value="b"):
            human = _profile_for(Handler(), self.conn)
        bot = _profile_for_actor({"profile_id": self.b["id"]}, self.conn)
        self.assertEqual(human["id"], self.a["id"])
        self.assertEqual(bot["id"], self.b["id"])

    def test_duplicate_listings_and_reactions_collapse_in_group_view(self):
        add_listing(self.conn, self.a["id"], "skill", "https://github.com/acme/tools/tree/main/skill")
        add_listing(self.conn, self.b["id"], "skill", "https://github.com/acme/tools/tree/main/skill")
        link_profiles(self.conn, self.a["id"], self.b["id"])
        self.assertEqual(len(list_profile_listings(self.conn, self.b["id"])), 1)
        self.conn.execute("INSERT INTO practices(id, author_profile_id, body, published_at, updated_at) VALUES ('p', ?, '{}', 'now', 'now')", (self.c["id"],))
        self.conn.execute("INSERT INTO practice_reactions(profile_id,target_type,target_id,reaction,created_at) VALUES (?, 'practice','p','like','one'), (?, 'practice','p','like','two')", (self.a["id"], self.b["id"]))
        decorated = decorate_practices(self.conn, [{"id": "p"}], self.b["id"])[0]
        self.assertEqual(decorated["like_count"], 1)
        self.assertTrue(decorated["liked_by_me"])
        result = set_reaction(self.conn, self.b["id"], "practice", "p", "like", False)
        self.assertFalse(result["active"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM practice_reactions WHERE target_id='p'").fetchone()[0], 0)

    def test_split_restores_each_profile_listing(self):
        first = add_listing(self.conn, self.a["id"], "bundle", "https://github.com/acme/first")
        second = add_listing(self.conn, self.b["id"], "bundle", "https://github.com/acme/second")
        link_profiles(self.conn, self.a["id"], self.b["id"])
        unlink_profile(self.conn, self.a["id"], self.b["id"])
        self.assertEqual([item["id"] for item in list_profile_listings(self.conn, self.a["id"])], [first["id"]])
        self.assertEqual([item["id"] for item in list_profile_listings(self.conn, self.b["id"])], [second["id"]])

    def test_practices_and_uses_merge_then_return_to_original_profiles(self):
        self.conn.execute("INSERT INTO practices(id, author_profile_id, body, published_at, updated_at) VALUES ('p', ?, '{\"root\":{}}', 'now', 'now')", (self.b["id"],))
        self.conn.execute("INSERT INTO practice_reactions(profile_id,target_type,target_id,reaction,created_at) VALUES (?, 'practice','p','use','one'), (?, 'practice','p','use','two')", (self.a["id"], self.b["id"]))
        self.conn.commit()
        link_profiles(self.conn, self.a["id"], self.b["id"])
        self.assertEqual([item["id"] for item in list_profile_practices(self.conn, self.a["id"])], ["p"])
        self.assertTrue(any(activity["type"] == "practice" for activity in list_profile_activity(self.conn, self.a["id"])))
        self.assertEqual(len(list_used(self.conn, self.a["id"])), 1)
        unlink_profile(self.conn, self.a["id"], self.b["id"])
        self.assertEqual(list_profile_practices(self.conn, self.a["id"]), [])
        self.assertEqual([item["id"] for item in list_profile_practices(self.conn, self.b["id"])], ["p"])
        self.assertEqual(len(list_used(self.conn, self.a["id"])), 1)
        self.assertEqual(len(list_used(self.conn, self.b["id"])), 1)


if __name__ == "__main__":
    unittest.main()
