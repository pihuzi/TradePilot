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


class EvidenceCategory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'test.db')

    def tearDown(self):
        self.tmp.cleanup()

    def test_category_filters_evidence_independently_of_source_type(self):
        with tp.connect(self.path) as db:
            icp = tp.icp_create(db, {'supplier': 'Factory', 'product': 'Belt',
                'application': 'Conveying', 'countries': ['Germany'],
                'industries': ['Machinery'], 'roles': ['Buyer']})['icp_id']
            tp.approve_icp(db, icp, 'Alice')
            cid = tp.discover(db, icp, [{'name': 'Example', 'website': 'https://example.org',
                'source_url': 'https://directory.example.org/example'}])[0]['company_id']
            product = tp.add_evidence(db, cid, {'claim': 'Belts', 'excerpt': 'Industrial belts',
                'source_url': 'https://example.org/products', 'source_type': 'official_website',
                'evidence_category': 'product'})
            tp.add_evidence(db, cid, {'claim': 'Equipment', 'excerpt': 'New loom',
                'source_url': 'https://example.org/equipment', 'source_type': 'official_website',
                'evidence_category': 'equipment'})
            self.assertEqual(product['evidence_category'], 'product')
            self.assertEqual([e['evidence_id'] for e in tp.list_evidence(db, cid, 'product')],
                             [product['evidence_id']])
            with self.assertRaises(ValueError):
                tp.add_evidence(db, cid, {'claim': 'Unknown', 'excerpt': 'Text',
                    'source_url': 'https://example.org/unknown', 'evidence_category': 'invented'})

    def test_v3_rows_migrate_as_other_without_changing_legacy_values(self):
        with sqlite3.connect(self.path) as db:
            db.row_factory = sqlite3.Row
            db.executescript(tp.SCHEMA)
            migrate_v1(db)
            migrate_v2(db)
            migrate_v3(db)
            db.execute("INSERT INTO suppliers(id,name) VALUES(1,'Factory')")
            db.execute("INSERT INTO icp_profiles(id,supplier_id,version,data,status,created_at) VALUES(1,1,1,'{}','approved','2026-01-01')")
            db.execute("INSERT INTO company_master(id,name,website,domain,created_at) VALUES(1,'Example','https://example.org','example.org','2026-01-01')")
            db.execute("INSERT INTO companies(id,icp_id,name,website,domain,created_at,master_company_id) VALUES(1,1,'Example','https://example.org','example.org','2026-01-01',1)")
            db.execute("INSERT INTO evidence_records(id,company_id,claim,excerpt,source_url,source_type,collected_at,status,confidence,verification) VALUES(7,1,'Product','Belt','https://example.org/products','official_website','2026-01-02','observed','low','unverified')")
        with tp.connect(self.path) as db:
            record = db.execute('SELECT * FROM evidence_records WHERE id=7').fetchone()
            self.assertEqual(record['evidence_category'], 'other')
            self.assertEqual(record['excerpt'], 'Belt')
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 12)
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
        with sqlite3.connect(self.path + '.pre-evidence-category-v4.bak') as backup:
            self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0], 3)
        with sqlite3.connect(self.path + '.pre-evidence-criteria-v5.bak') as backup:
            self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0], 4)


if __name__ == '__main__':
    unittest.main()
