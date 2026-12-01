import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tradepilot as tp


class MigrationRunner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'migration.db')

    def tearDown(self):
        self.tmp.cleanup()

    def test_current_database_skips_migration_functions_on_reopen(self):
        with tp.connect(self.path) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 23)
        with patch('migrations.company_master_v1.migrate', side_effect=AssertionError('migration repeated')):
            with tp.connect(self.path) as db:
                self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 23)

    def test_future_database_is_rejected_before_schema_changes(self):
        with sqlite3.connect(self.path) as db:
            db.execute('PRAGMA user_version=999')
            db.execute('CREATE TABLE marker(id INTEGER PRIMARY KEY)')
        with self.assertRaisesRegex(ValueError, '版本'):
            tp.connect(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 999)
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='suppliers'").fetchone())

    def test_v0_snapshot_precedes_bootstrap_tables(self):
        with sqlite3.connect(self.path) as db:
            db.execute('''CREATE TABLE companies(id INTEGER PRIMARY KEY, icp_id INTEGER NOT NULL,
                name TEXT NOT NULL, country TEXT, website TEXT NOT NULL, domain TEXT NOT NULL,
                industry TEXT, description TEXT, status TEXT NOT NULL DEFAULT 'discovered',
                score INTEGER, created_at TEXT NOT NULL, UNIQUE(icp_id,domain))''')
        with tp.connect(self.path) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 23)
        with sqlite3.connect(self.path + '.pre-company-master-v1.bak') as backup:
            names = {row[0] for row in backup.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertEqual(names, {'companies'})


if __name__ == '__main__':
    unittest.main()
