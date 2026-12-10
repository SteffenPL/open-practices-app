import sqlite3
import unittest

from server.db import initialize_schema


class SchemaMigrationTests(unittest.TestCase):
    def test_adds_reader_description_column_to_existing_artifact_table(self):
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        initialize_schema(conn)
        conn.execute("INSERT INTO profiles(id, google_subject) VALUES ('p1', 's1')")
        conn.execute("INSERT INTO artifacts(id, profile_id, category, title, slug) VALUES ('a1', 'p1', 'bundle', 'Setup', 'setup')")
        conn.execute("ALTER TABLE artifacts DROP COLUMN reader_description")

        initialize_schema(conn)

        columns = {row['name'] for row in conn.execute('PRAGMA table_info(artifacts)')}
        self.assertIn('reader_description', columns)
        self.assertEqual(conn.execute("SELECT reader_description FROM artifacts WHERE id='a1'").fetchone()[0], '')
        initialize_schema(conn)
        conn.close()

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

    def test_discussion_migration_preserves_comment_ids_threads_and_reactions(self):
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        initialize_schema(conn)
        conn.execute("INSERT INTO profiles(id, google_subject) VALUES ('p1', 's1')")
        conn.execute("INSERT INTO practices(id, author_profile_id, body, published_at, updated_at) VALUES ('practice-1', 'p1', '{}', '2026-12-07T00:00:00Z', '2026-12-07T00:00:00Z')")
        conn.execute('DROP TABLE practice_replies')
        conn.execute('''CREATE TABLE practice_replies (
            id TEXT PRIMARY KEY, practice_id TEXT NOT NULL REFERENCES practices(id),
            author_profile_id TEXT NOT NULL REFERENCES profiles(id), body TEXT NOT NULL,
            published_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            reply_to_id TEXT REFERENCES practice_replies(id) ON DELETE SET NULL, deleted_at TEXT,
            author_actor_type TEXT NOT NULL DEFAULT 'human', author_bot_id TEXT,
            editor_actor_type TEXT, editor_bot_id TEXT, editor_profile_id TEXT)''')
        conn.executemany('''INSERT INTO practice_replies
            (id, practice_id, author_profile_id, body, published_at, updated_at, reply_to_id)
            VALUES (?, 'practice-1', 'p1', '{}', ?, ?, ?)''', [
            ('comment-1', '2026-12-07T00:01:00Z', '2026-12-07T00:01:00Z', None),
            ('comment-2', '2026-12-07T00:02:00Z', '2026-12-07T00:02:00Z', 'comment-1'),
        ])
        conn.execute('DROP TABLE practice_reactions')
        conn.execute('''CREATE TABLE practice_reactions (
            profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            target_type TEXT NOT NULL CHECK (target_type IN ('practice', 'reply')),
            target_id TEXT NOT NULL, reaction TEXT NOT NULL CHECK (reaction IN ('like', 'use')),
            created_at TEXT NOT NULL, PRIMARY KEY (profile_id, target_type, target_id, reaction))''')
        conn.execute("INSERT INTO practice_reactions VALUES ('p1', 'practice', 'practice-1', 'like', '2026-12-07T00:03:00Z')")
        conn.execute("INSERT INTO practice_reactions VALUES ('p1', 'reply', 'comment-1', 'like', '2026-12-07T00:04:00Z')")
        conn.commit()

        initialize_schema(conn)

        comments = conn.execute('SELECT id, practice_id, reply_to_id FROM practice_replies ORDER BY id').fetchall()
        self.assertEqual([tuple(row) for row in comments], [
            ('comment-1', 'practice-1', None), ('comment-2', 'practice-1', 'comment-1'),
        ])
        reactions = conn.execute('SELECT target_type, target_id, reaction FROM practice_reactions ORDER BY target_type').fetchall()
        self.assertEqual([tuple(row) for row in reactions], [
            ('practice', 'practice-1', 'like'), ('reply', 'comment-1', 'like'),
        ])
        conn.close()


if __name__ == '__main__':
    unittest.main()
