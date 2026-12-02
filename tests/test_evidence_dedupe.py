import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tradepilot as tp
from migrations.company_master_v1 import migrate as migrate_v1
from migrations.company_icp_v2 import migrate as migrate_v2
from migrations.prospect_candidates_v3 import migrate as migrate_v3
from migrations.evidence_category_v4 import migrate as migrate_v4
from migrations.evidence_criteria_v5 import migrate as migrate_v5


ICP = {'supplier': 'Factory', 'product': 'Belt', 'application': 'Conveying',
       'countries': ['Germany'], 'industries': ['Machinery'], 'roles': ['Buyer']}


class EvidenceDedupe(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'test.db')

    def tearDown(self):
        self.tmp.cleanup()

    def test_same_content_across_urls_returns_one_record(self):
        with tp.connect(self.path) as db:
            icp = tp.icp_create(db, ICP)['icp_id']
            tp.approve_icp(db, icp, 'Alice')
            cid = tp.discover(db, icp, [{'name': 'Example', 'website': 'https://example.org',
                'source_url': 'https://directory.example.org/example'}])[0]['company_id']
            first = tp.add_evidence(db, cid, {'claim': 'Product',
                'excerpt': ' Industrial   belts ',
                'source_url': 'https://www.example.org/products?utm_source=a'})
            second = tp.add_evidence(db, cid, {'claim': 'Product line',
                'excerpt': 'industrial belts',
                'source_url': 'https://example.org/products?utm_source=b#details'})
            self.assertEqual(first['evidence_id'], second['evidence_id'])
            self.assertEqual(first['content_hash'], second['content_hash'])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence_records').fetchone()[0], 2)

    def test_same_excerpt_keeps_distinct_status_and_source_type(self):
        with tp.connect(self.path) as db:
            icp = tp.icp_create(db, ICP)['icp_id']
            tp.approve_icp(db, icp, 'Alice')
            cid = tp.discover(db, icp, [{'name': 'Example', 'website': 'https://example.org',
                'source_url': 'https://directory.example.org/example'}])[0]['company_id']
            base = {'claim': 'Product', 'excerpt': 'Industrial belts',
                    'source_url': 'https://example.org/products'}
            inferred = tp.add_evidence(db, cid, {**base, 'status': 'inferred'})
            observed = tp.add_evidence(db, cid, {**base, 'status': 'observed',
                'source_url': 'https://example.org/about'})
            official = tp.add_evidence(db, cid, {**base, 'source_type': 'official_website',
                'source_url': 'https://example.org/catalog'})
            self.assertEqual(len({inferred['evidence_id'], observed['evidence_id'],
                                  official['evidence_id']}), 3)
            self.assertEqual(inferred['content_hash'], observed['content_hash'])
            self.assertEqual(observed['content_hash'], official['content_hash'])

    def test_legacy_duplicate_rows_remain_but_score_once(self):
        with sqlite3.connect(self.path) as db:
            db.row_factory = sqlite3.Row
            db.executescript(tp.SCHEMA)
            for migration in (migrate_v1, migrate_v2, migrate_v3, migrate_v4, migrate_v5):
                migration(db)
            db.execute("INSERT INTO suppliers(id,name) VALUES(1,'Factory')")
            db.execute('INSERT INTO icp_profiles(id,supplier_id,version,data,status,created_at) VALUES(1,1,1,?,?,?)',
                       (json.dumps(ICP), 'approved', '2026-01-01'))
            db.execute("INSERT INTO company_master(id,name,website,domain,created_at) VALUES(1,'Example','https://example.org','example.org','2026-01-01')")
            db.execute("INSERT INTO companies(id,icp_id,name,country,website,domain,industry,created_at,master_company_id) VALUES(1,1,'Example','Germany','https://example.org','example.org','Machinery','2026-01-01',1)")
            for identifier, source in ((7, 'https://example.org/products'),
                                       (8, 'https://example.org/products?utm_source=mail')):
                db.execute('''INSERT INTO evidence_records(id,company_id,claim,excerpt,source_url,
                    source_type,collected_at,status,confidence,verification)
                    VALUES(?,1,'Product','Industrial belts',?,'official_website',
                    '2026-01-02','observed','high','verified')''', (identifier, source))
        with tp.connect(self.path) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 38)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence_records').fetchone()[0], 2)
            self.assertEqual(db.execute('SELECT COUNT(DISTINCT content_hash) FROM evidence_records').fetchone()[0], 1)
            assessment = tp.assess(db, 1)
            self.assertEqual(assessment['score'], 0)
            self.assertEqual(assessment['evidence_confidence'], 50)
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
        with sqlite3.connect(self.path + '.pre-evidence-dedupe-v6.bak') as backup:
            self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0], 5)


if __name__ == '__main__':
    unittest.main()
