import importlib.util
import sqlite3
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("body_first_migration", ROOT / "scripts/deploy/migrate-body-first.py")
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


class BodyFirstMigrationTests(unittest.TestCase):
    def test_flattens_legacy_content_and_keeps_replies(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "app.sqlite"
            db = sqlite3.connect(path)
            db.executescript("""
              CREATE TABLE practices(id TEXT PRIMARY KEY, title TEXT, body TEXT, published_at TEXT);
              CREATE TABLE elements(id TEXT PRIMARY KEY, practice_id TEXT, position INTEGER, name TEXT, description TEXT, require_options TEXT, reject_options TEXT);
              CREATE TABLE options(id TEXT PRIMARY KEY, element_id TEXT, position INTEGER, name TEXT, description TEXT, tool_id TEXT);
              CREATE TABLE tools(id TEXT PRIMARY KEY, name TEXT);
              CREATE TABLE practice_tool_setups(practice_id TEXT, tool_id TEXT, install_command TEXT, notes TEXT);
              CREATE TABLE comments(id TEXT PRIMARY KEY, practice_id TEXT, body TEXT);
              INSERT INTO practices VALUES('p1','Routine','Start with a small step.','2026-01-01');
              INSERT INTO elements VALUES('e1','p1',0,'Before you start','Check the inputs.','["o1"]','[]');
              INSERT INTO options VALUES('o1','e1',0,'Use a clean profile','Avoid existing state.','t1');
              INSERT INTO tools VALUES('t1','Editor');
              INSERT INTO practice_tool_setups VALUES('p1','t1','editor --clean','Keep the session isolated.');
              INSERT INTO comments VALUES('c1','p1','Helpful reply');
            """)
            db.commit(); db.close()
            MIGRATION.migrate(path)
            MIGRATION.migrate(path)
            db = sqlite3.connect(path)
            body = db.execute("SELECT body FROM practices WHERE id='p1'").fetchone()[0]
            self.assertIn('Routine', body)
            self.assertIn('Start with a small step.', body)
            self.assertIn('Check the inputs.', body)
            self.assertIn('Avoid existing state.', body)
            self.assertIn('uses Editor', body)
            self.assertIn('Shown when: Use a clean profile', body)
            self.assertIn('editor --clean', body)
            self.assertIn('Keep the session isolated.', body)
            self.assertNotIn('title', {r[1] for r in db.execute('PRAGMA table_info(practices)')})
            self.assertEqual(db.execute("SELECT body FROM comments WHERE id='c1'").fetchone()[0], 'Helpful reply')
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertFalse({'elements', 'options'} & tables)
            self.assertTrue({'practice_reactions', 'saved_practices'} <= tables)
            db.close()


if __name__ == "__main__":
    unittest.main()
