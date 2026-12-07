import sqlite3
import unittest

from server.db import initialize_schema


class SchemaMigrationTests(unittest.TestCase):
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
