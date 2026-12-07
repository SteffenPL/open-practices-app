import sqlite3
import unittest

from server.db import initialize_schema


class SchemaMigrationTests(unittest.TestCase):
    def test_migrates_legacy_listings_idempotently_into_artifacts(self):
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        conn.executescript('''
            CREATE TABLE profiles (id TEXT PRIMARY KEY, google_subject TEXT NOT NULL UNIQUE, display_name TEXT, github_handle TEXT, picture_url TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE github_listings (id TEXT PRIMARY KEY, profile_id TEXT NOT NULL REFERENCES profiles(id), category TEXT NOT NULL, name TEXT NOT NULL, source_url TEXT NOT NULL, github_owner TEXT NOT NULL, github_repo TEXT NOT NULL, github_folder TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, actor_type TEXT NOT NULL DEFAULT 'human', actor_bot_id TEXT);
            INSERT INTO profiles(id, google_subject) VALUES ('profile-uuid', 's1');
            INSERT INTO github_listings(id, profile_id, category, name, source_url, github_owner, github_repo, github_folder, created_at, actor_type, actor_bot_id)
            VALUES ('11111111-1111-4111-8111-111111111111', 'profile-uuid', 'skill', 'Review a patch', 'https://github.com/ada/skills/tree/release/review', 'ada', 'skills', 'review', '2026-12-01T00:00:00Z', 'bot', 'bot-1');
            INSERT INTO github_listings(id, profile_id, category, name, source_url, github_owner, github_repo, github_folder, created_at)
            VALUES ('22222222-2222-4222-8222-222222222222', 'profile-uuid', 'skill', 'Review a patch', 'https://github.com/grace/skills', 'grace', 'skills', '', '2026-12-02T00:00:00Z');
            INSERT INTO github_listings(id, profile_id, category, name, source_url, github_owner, github_repo, github_folder, created_at)
            VALUES ('33333333-3333-4333-8333-333333333333', 'profile-uuid', 'bundle', 'Review a patch', 'https://github.com/lin/bundle', 'lin', 'bundle', '', '2026-12-03T00:00:00Z');
        ''')

        initialize_schema(conn)
        initialize_schema(conn)

        artifact = conn.execute("SELECT * FROM artifacts WHERE id='11111111-1111-4111-8111-111111111111'").fetchone()
        self.assertEqual(artifact['id'], '11111111-1111-4111-8111-111111111111')
        self.assertEqual(artifact['profile_id'], 'profile-uuid')
        self.assertEqual(artifact['category'], 'skill')
        self.assertEqual(artifact['title'], 'Review a patch')
        self.assertEqual(artifact['slug'], 'review-a-patch')
        self.assertEqual((artifact['github_owner'], artifact['github_repo'], artifact['github_folder'], artifact['github_ref']), ('ada', 'skills', 'review', 'release'))
        self.assertEqual((artifact['actor_type'], artifact['actor_bot_id']), ('bot', 'bot-1'))
        self.assertEqual(conn.execute("SELECT slug FROM artifacts WHERE id='22222222-2222-4222-8222-222222222222'").fetchone()[0], 'review-a-patch-2')
        self.assertEqual(conn.execute("SELECT slug FROM artifacts WHERE id='33333333-3333-4333-8333-333333333333'").fetchone()[0], 'review-a-patch')
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0], 3)
        conn.close()

    def test_adds_discussion_relationships_without_rebuilding_existing_practices(self):
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        conn.executescript('''
            CREATE TABLE profiles (id TEXT PRIMARY KEY, google_subject TEXT NOT NULL UNIQUE, display_name TEXT, github_handle TEXT, picture_url TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE practices (id TEXT PRIMARY KEY, author_profile_id TEXT NOT NULL REFERENCES profiles(id), body TEXT NOT NULL, published_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            INSERT INTO profiles(id, google_subject) VALUES ('p1', 's1');
            INSERT INTO practices(id, author_profile_id, body, published_at, updated_at) VALUES ('old', 'p1', '{}', '2026-12-07T00:00:00Z', '2026-12-07T00:00:00Z');
        ''')

        initialize_schema(conn)

        columns = {row['name'] for row in conn.execute('PRAGMA table_info(practices)')}
        self.assertIn('parent_practice_id', columns)
        self.assertIsNotNone(conn.execute("SELECT id FROM practices WHERE id='old'").fetchone())
        self.assertIsNotNone(conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='practice_replies'").fetchone())
        conn.close()


if __name__ == '__main__':
    unittest.main()
