import sqlite3
import unittest

from server.profiles import ensure_profile, get_profile, update_profile


class ProfilePersistenceTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.execute('''CREATE TABLE profiles (
            id TEXT PRIMARY KEY, google_subject TEXT UNIQUE NOT NULL,
            display_name TEXT, github_handle TEXT, picture_url TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )''')

    def tearDown(self):
        self.db.close()

    def test_google_subject_resolves_to_stable_private_profile_id(self):
        first = ensure_profile(self.db, 'oauth-subject-secret')
        again = ensure_profile(self.db, 'oauth-subject-secret')
        self.assertEqual(first['id'], again['id'])
        self.assertNotEqual(first['id'], 'oauth-subject-secret')
        self.assertNotIn('google_subject', get_profile(self.db, first['id']).keys())

    def test_owner_can_persist_public_identity_preferences(self):
        profile = ensure_profile(self.db, 'subject')
        # Existing unverified values remain stored but cannot be set through the public profile API.
        self.db.execute("UPDATE profiles SET github_handle='legacy-handle' WHERE id=?", (profile['id'],))
        updated = update_profile(self.db, profile['id'], {
            'displayName': 'Ada Lovelace',
            'pictureUrl': 'https://images.example/ada.png',
        })
        self.assertEqual(dict(updated), {
            'id': profile['id'], 'display_name': 'Ada Lovelace',
            'github_handle': 'legacy-handle', 'picture_url': 'https://images.example/ada.png',
        })
        self.assertIsNone(get_profile(self.db, 'missing-profile'))

    def test_update_rejects_unknown_profile_fields(self):
        profile = ensure_profile(self.db, 'subject')
        with self.assertRaises(ValueError):
            update_profile(self.db, profile['id'], {'google_subject': 'attacker'})

    def test_update_rejects_manual_github_handle_submission(self):
        profile = ensure_profile(self.db, 'subject')
        with self.assertRaises(ValueError):
            update_profile(self.db, profile['id'], {'githubHandle': 'unverified'})


if __name__ == '__main__':
    unittest.main()
