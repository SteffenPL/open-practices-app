import sqlite3
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from server.db import initialize_schema
from server.groups import choose_primary, group_members, link_profiles, member_ids, primary_id, unlink_profile
from server.listings import add_listing, list_profile_listings
from server.reactions import decorate_practices, list_used, set_reaction
from server.profiles import ensure_profile, get_group_profile, get_profile, update_profile
from server.profiles import list_profile_activity, list_profile_practices, search_public_profiles
from server.api import _profile_dto, _profile_for, _profile_for_actor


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

    def test_mentions_find_the_public_group_identity_once(self):
        link_profiles(self.conn, self.a["id"], self.b["id"])
        update_profile(self.conn, self.a["id"], {"displayName": "Élodie Writer"})
        expected = [{"id": self.a["id"], "display_name": "Élodie Writer"}]
        self.assertEqual(search_public_profiles(self.conn, "élo"), expected)
        self.conn.execute("UPDATE profiles SET github_handle='writer-dev' WHERE id=?", (self.a["id"],))
        self.assertEqual(search_public_profiles(self.conn, "@writer-dev"), [])
        self.conn.execute("INSERT INTO github_account_claims(profile_id, github_user_id, github_login) VALUES (?, '42', 'verified-login')", (self.a["id"],))
        self.assertEqual(search_public_profiles(self.conn, "@verified-login"), expected)
        self.assertEqual(search_public_profiles(self.conn, "%"), [])
        self.assertEqual(search_public_profiles(self.conn, ""), [])

    def test_public_profile_dto_uses_only_an_active_github_claim(self):
        self.conn.execute("UPDATE profiles SET github_handle='legacy-login' WHERE id=?", (self.a["id"],))
        self.assertIsNone(_profile_dto(self.conn, get_profile(self.conn, self.a["id"]))["githubHandle"])
        self.conn.execute("INSERT INTO github_account_claims(profile_id, github_user_id, github_login) VALUES (?, '43', 'verified-login')", (self.a["id"],))
        self.assertEqual(_profile_dto(self.conn, get_profile(self.conn, self.a["id"]))["githubHandle"], "verified-login")
        self.conn.execute("DELETE FROM github_account_claims WHERE profile_id=?", (self.a["id"],))
        self.assertIsNone(_profile_dto(self.conn, get_profile(self.conn, self.a["id"]))["githubHandle"])

    def test_original_admin_cannot_replace_the_groups_chosen_identity(self):
        link_profiles(self.conn, self.a["id"], self.b["id"])
        update_profile(self.conn, self.a["id"], {"displayName": "Shared identity"})
        update_profile(self.conn, self.a["id"], {"displayName": "Original only"}, merged_view=False)
        self.assertEqual(get_group_profile(self.conn, self.b["id"])["display_name"], "Shared identity")
        self.assertEqual(get_profile(self.conn, self.a["id"])["display_name"], "Original only")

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

    def test_group_identity_keeps_custom_choice_and_restores_originals_after_unlink(self):
        self.conn.execute("UPDATE profiles SET display_name='Ada', picture_url='ada.png' WHERE id=?", (self.a["id"],))
        self.conn.execute("UPDATE profiles SET display_name='Grace', picture_url='grace.png' WHERE id=?", (self.b["id"],))
        link_profiles(self.conn, self.a["id"], self.b["id"])
        self.assertEqual(get_group_profile(self.conn, self.b["id"])["display_name"], "Ada")
        choose_primary(self.conn, self.a["id"], self.b["id"])
        self.assertEqual((get_group_profile(self.conn, self.a["id"])["display_name"], get_group_profile(self.conn, self.a["id"])["picture_url"]), ("Grace", "grace.png"))
        update_profile(self.conn, self.b["id"], {"displayName": "Chosen", "pictureUrl": "chosen.png"})
        choose_primary(self.conn, self.a["id"], self.a["id"])
        self.assertEqual((get_group_profile(self.conn, self.a["id"])["display_name"], get_group_profile(self.conn, self.a["id"])["picture_url"]), ("Chosen", "chosen.png"))
        unlink_profile(self.conn, self.a["id"], self.b["id"])
        self.assertEqual((get_profile(self.conn, self.a["id"])["display_name"], get_profile(self.conn, self.a["id"])["picture_url"]), ("Ada", "ada.png"))
        self.assertEqual((get_profile(self.conn, self.b["id"])["display_name"], get_profile(self.conn, self.b["id"])["picture_url"]), ("Grace", "grace.png"))

    def test_unedited_group_identity_uses_new_primary_defaults(self):
        self.conn.execute("UPDATE profiles SET display_name='Ada', picture_url='ada.png' WHERE id=?", (self.a["id"],))
        self.conn.execute("UPDATE profiles SET display_name='Grace', picture_url='grace.png' WHERE id=?", (self.b["id"],))
        link_profiles(self.conn, self.a["id"], self.b["id"])
        choose_primary(self.conn, self.a["id"], self.b["id"])
        self.assertEqual((get_group_profile(self.conn, self.a["id"])["display_name"], get_group_profile(self.conn, self.a["id"])["picture_url"]), ("Grace", "grace.png"))

    def test_unlinking_primary_from_three_member_group_backfills_remaining_defaults(self):
        self.conn.execute("UPDATE profiles SET display_name='Ada' WHERE id=?", (self.a["id"],))
        self.conn.execute("UPDATE profiles SET display_name='Grace' WHERE id=?", (self.b["id"],))
        self.conn.execute("UPDATE profiles SET display_name='Lin' WHERE id=?", (self.c["id"],))
        link_profiles(self.conn, self.a["id"], self.b["id"])
        link_profiles(self.conn, self.a["id"], self.c["id"])

        unlink_profile(self.conn, self.a["id"], self.a["id"])

        new_primary = primary_id(self.conn, self.b["id"])
        self.assertEqual(get_group_profile(self.conn, self.b["id"])["display_name"], get_profile(self.conn, new_primary)["display_name"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM profile_identity_preferences WHERE profile_id IN (?, ?)", (self.b["id"], self.c["id"])).fetchone()[0], 2)

    def test_non_custom_group_defaults_follow_owner_admin_updates(self):
        self.conn.execute("UPDATE profiles SET display_name='Grace' WHERE id=?", (self.b["id"],))
        link_profiles(self.conn, self.a["id"], self.b["id"])
        choose_primary(self.conn, self.a["id"], self.b["id"])
        update_profile(self.conn, self.b["id"], {"displayName": "Updated Google default"}, merged_view=False)
        self.assertEqual(get_group_profile(self.conn, self.a["id"])["display_name"], "Updated Google default")

    def test_legacy_linked_group_without_preference_rows_can_be_customized_and_unlinked(self):
        self.conn.execute("UPDATE profiles SET display_name='Ada' WHERE id=?", (self.a["id"],))
        self.conn.execute("UPDATE profiles SET display_name='Grace' WHERE id=?", (self.b["id"],))
        link_profiles(self.conn, self.a["id"], self.b["id"])
        self.conn.execute("DELETE FROM profile_identity_preferences")
        self.assertEqual(get_group_profile(self.conn, self.b["id"])["display_name"], "Ada")
        update_profile(self.conn, self.a["id"], {"displayName": "Merged legacy choice"})
        self.assertEqual(get_group_profile(self.conn, self.b["id"])["display_name"], "Merged legacy choice")
        unlink_profile(self.conn, self.a["id"], self.a["id"])
        self.assertEqual(get_profile(self.conn, self.b["id"])["display_name"], "Grace")

    def test_human_sessions_use_primary_while_bearer_actors_keep_original_owner(self):
        link_profiles(self.conn, self.a["id"], self.b["id"])
        self.conn.commit()
        class Handler:
            headers = {}
        with patch("server.google_login.session_owner", return_value="b"):
            human = _profile_for(Handler(), self.conn, write=True)
        self.assertTrue(self.conn.in_transaction, "profile scope must remain locked through the caller's write")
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
