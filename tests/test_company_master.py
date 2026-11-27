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


class CompanyMaster(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'test.db')

    def tearDown(self):
        self.tmp.cleanup()

    def test_two_icps_share_one_master_company(self):
        with tp.connect(self.path) as db:
            first = tp.icp_create(db, ICP)['icp_id']
            second = tp.icp_create(db, {**ICP, 'product': 'Another belt'})['icp_id']
            tp.approve_icp(db, first, 'Alice')
            tp.approve_icp(db, second, 'Alice')
            a = tp.discover(db, first, [CANDIDATE])[0]
            b = tp.discover(db, second, [{**CANDIDATE, 'website': 'https://example.org'}])[0]
            self.assertNotEqual(a['company_id'], b['company_id'])
            self.assertEqual(a['master_company_id'], b['master_company_id'])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM company_master').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM companies').fetchone()[0], 2)

    def test_existing_companies_are_linked_idempotently(self):
        with sqlite3.connect(self.path) as db:
            db.executescript('''
                CREATE TABLE suppliers(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
                CREATE TABLE icp_profiles(id INTEGER PRIMARY KEY, supplier_id INTEGER NOT NULL, version INTEGER NOT NULL, data TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE companies(id INTEGER PRIMARY KEY, icp_id INTEGER NOT NULL, name TEXT NOT NULL, country TEXT, website TEXT NOT NULL, domain TEXT NOT NULL, industry TEXT, description TEXT, status TEXT NOT NULL, score INTEGER, created_at TEXT NOT NULL, UNIQUE(icp_id,domain));
                CREATE TABLE evidence_records(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), claim TEXT NOT NULL, excerpt TEXT NOT NULL, source_url TEXT NOT NULL, source_type TEXT NOT NULL, published_at TEXT, collected_at TEXT NOT NULL, status TEXT NOT NULL, confidence TEXT NOT NULL, verification TEXT NOT NULL, UNIQUE(company_id,source_url,excerpt));
                INSERT INTO suppliers VALUES(1,'Factory');
                INSERT INTO icp_profiles VALUES(1,1,1,'{}','approved','2026-01-01');
                INSERT INTO icp_profiles VALUES(2,1,2,'{}','approved','2026-01-01');
                INSERT INTO companies VALUES(5,1,'First','DE','https://example.org','example.org',NULL,NULL,'qualified',90,'2026-01-01');
                INSERT INTO companies VALUES(9,2,'Second','DE','https://example.org','example.org',NULL,NULL,'discovered',NULL,'2026-01-02');
                INSERT INTO evidence_records VALUES(4,9,'Published products','Industrial belt','https://example.org/products','official_website',NULL,'2026-01-02','observed','low','unverified');
            ''')
        for _ in range(2):
            with tp.connect(self.path) as db:
                links = db.execute('SELECT id,master_company_id,status,score FROM companies ORDER BY id').fetchall()
                self.assertEqual([x['id'] for x in links], [5, 9])
                self.assertEqual(links[0]['master_company_id'], links[1]['master_company_id'])
                self.assertEqual((links[0]['status'], links[0]['score']), ('qualified', 90))
                self.assertEqual(db.execute('SELECT COUNT(*) FROM company_master').fetchone()[0], 1)
                self.assertEqual(db.execute('SELECT company_id FROM evidence_records WHERE id=4').fetchone()[0], 9)
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
        with sqlite3.connect(self.path + '.pre-company-master-v1.bak') as backup:
            self.assertEqual(backup.execute('SELECT COUNT(*) FROM companies').fetchone()[0], 2)
            self.assertNotIn('master_company_id', [row[1] for row in backup.execute('PRAGMA table_info(companies)')])


if __name__ == '__main__':
    unittest.main()
