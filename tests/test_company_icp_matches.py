import sqlite3
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tradepilot as tp


ICP = {'supplier': 'Factory', 'product': 'Industrial belt', 'application': 'Conveying',
       'countries': ['Germany'], 'industries': ['Machinery'], 'roles': ['Procurement']}
CANDIDATE = {'name': 'Example GmbH', 'website': 'https://www.example.org/products',
             'source_url': 'https://directory.example.org/ex', 'country': 'Germany'}


class CompanyIcpMatches(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'test.db')

    def tearDown(self):
        self.tmp.cleanup()

    def test_discovery_creates_one_match_per_icp(self):
        with tp.connect(self.path) as db:
            first = tp.icp_create(db, ICP)['icp_id']
            second = tp.icp_create(db, {**ICP, 'product': 'Another belt'})['icp_id']
            for icp_id in (first, second):
                tp.approve_icp(db, icp_id, 'Alice')
            a = tp.discover(db, first, [CANDIDATE])[0]
            b = tp.discover(db, second, [CANDIDATE])[0]
            tp.discover(db, first, [CANDIDATE])
            matches = db.execute('SELECT company_id,icp_id,prospect_id FROM company_icp_matches ORDER BY icp_id').fetchall()
            self.assertEqual(len(matches), 2)
            self.assertEqual([m['icp_id'] for m in matches], [first, second])
            self.assertEqual([m['prospect_id'] for m in matches], [a['company_id'], b['company_id']])
            self.assertEqual(matches[0]['company_id'], matches[1]['company_id'])
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_v1_database_backfills_matches_without_changing_prospects(self):
        with sqlite3.connect(self.path) as db:
            db.executescript('''
                CREATE TABLE suppliers(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
                CREATE TABLE icp_profiles(id INTEGER PRIMARY KEY, supplier_id INTEGER NOT NULL, version INTEGER NOT NULL, data TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE companies(id INTEGER PRIMARY KEY, icp_id INTEGER NOT NULL, name TEXT NOT NULL, country TEXT, website TEXT NOT NULL, domain TEXT NOT NULL, industry TEXT, description TEXT, status TEXT NOT NULL, score INTEGER, created_at TEXT NOT NULL, UNIQUE(icp_id,domain));
                INSERT INTO suppliers VALUES(1,'Factory');
                INSERT INTO icp_profiles VALUES(1,1,1,'{}','approved','2026-01-01');
                INSERT INTO icp_profiles VALUES(2,1,2,'{}','approved','2026-01-01');
                INSERT INTO companies VALUES(5,1,'First','DE','https://example.org','example.org',NULL,NULL,'qualified',90,'2026-01-01');
                INSERT INTO companies VALUES(9,2,'Second','DE','https://example.org','example.org',NULL,NULL,'discovered',NULL,'2026-01-02');
            ''')
            from migrations.company_master_v1 import migrate as migrate_v1
            migrate_v1(db)
        for _ in range(2):
            with tp.connect(self.path) as db:
                matches = db.execute('SELECT company_id,icp_id,prospect_id FROM company_icp_matches ORDER BY prospect_id').fetchall()
                self.assertEqual(len(matches), 2)
                self.assertEqual(matches[0]['company_id'], matches[1]['company_id'])
                self.assertEqual([m['prospect_id'] for m in matches], [5, 9])
                self.assertEqual(db.execute('SELECT status,score FROM companies WHERE id=5').fetchone()[:], ('qualified', 90))
                self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 11)
        with sqlite3.connect(self.path + '.pre-company-icp-v2.bak') as backup:
            self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0], 1)
            self.assertFalse(backup.execute("SELECT 1 FROM sqlite_master WHERE name='company_icp_matches'").fetchone())
        with sqlite3.connect(self.path + '.pre-candidates-v3.bak') as backup:
            self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0], 2)
            self.assertFalse(backup.execute("SELECT 1 FROM sqlite_master WHERE name='prospect_candidates'").fetchone())
        with sqlite3.connect(self.path + '.pre-evidence-category-v4.bak') as backup:
            self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0], 3)
            self.assertNotIn('evidence_category', [column[1] for column in backup.execute('PRAGMA table_info(evidence_records)')])
        with sqlite3.connect(self.path + '.pre-evidence-criteria-v5.bak') as backup:
            self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0], 4)

    def test_match_cannot_be_reassigned_to_unrelated_company(self):
        with tp.connect(self.path) as db:
            icp_id = tp.icp_create(db, ICP)['icp_id']
            other_icp_id = tp.icp_create(db, {**ICP, 'product': 'Other belt'})['icp_id']
            tp.approve_icp(db, icp_id, 'Alice')
            tp.approve_icp(db, other_icp_id, 'Alice')
            first = tp.discover(db, icp_id, [CANDIDATE])[0]
            second = tp.discover(db, other_icp_id, [{**CANDIDATE, 'name': 'Other',
                'website': 'https://other.example', 'source_url': 'https://directory.example.org/other'}])[0]
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute('UPDATE company_icp_matches SET company_id=? WHERE prospect_id=?',
                           (second['master_company_id'], first['company_id']))


if __name__ == '__main__':
    unittest.main()
