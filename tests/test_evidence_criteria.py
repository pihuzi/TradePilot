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


class EvidenceCriteria(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'test.db')

    def tearDown(self):
        self.tmp.cleanup()

    def test_evidence_links_to_actual_icp_conditions(self):
        with tp.connect(self.path) as db:
            icp = tp.icp_create(db, {'supplier': 'Factory', 'product': 'Belt',
                'application': 'Conveying', 'countries': ['Germany'],
                'industries': ['Machinery'], 'roles': ['Buyer']})['icp_id']
            tp.approve_icp(db, icp, 'Alice')
            cid = tp.discover(db, icp, [{'name': 'Example', 'website': 'https://example.org',
                'source_url': 'https://directory.example.org/example'}])[0]['company_id']
            item = {'claim': 'Makes machinery', 'excerpt': 'Machinery products',
                    'source_url': 'https://example.org/products',
                    'related_icp_criteria': [{'key': 'industries', 'value': 'Machinery'},
                                             {'key': 'countries', 'value': 'Germany'}]}
            evidence = tp.add_evidence(db, cid, item)
            self.assertEqual(evidence['related_icp_criteria'], item['related_icp_criteria'])
            self.assertEqual(tp.report(db, cid)['evidence'][-1]['related_icp_criteria'],
                             item['related_icp_criteria'])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence_icp_criteria').fetchone()[0], 2)
            other_icp = tp.icp_create(db, {'supplier': 'Factory', 'product': 'Other',
                'application': 'Conveying', 'countries': ['France'],
                'industries': ['Automotive'], 'roles': ['Buyer']})['icp_id']
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute('UPDATE evidence_icp_criteria SET icp_id=? WHERE evidence_id=?',
                           (other_icp, evidence['evidence_id']))
            with self.assertRaises(ValueError):
                tp.add_evidence(db, cid, {**item, 'excerpt': 'Other text',
                    'related_icp_criteria': [{'key': 'industries', 'value': 'Automotive'}]})
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence_records').fetchone()[0], 2)

    def test_v4_evidence_remains_unlinked_after_migration(self):
        with sqlite3.connect(self.path) as db:
            db.row_factory = sqlite3.Row
            db.executescript(tp.SCHEMA)
            for migration in (migrate_v1, migrate_v2, migrate_v3, migrate_v4):
                migration(db)
            db.execute("INSERT INTO suppliers(id,name) VALUES(1,'Factory')")
            db.execute("INSERT INTO icp_profiles(id,supplier_id,version,data,status,created_at) VALUES(1,1,1,'{}','approved','2026-01-01')")
            db.execute("INSERT INTO company_master(id,name,website,domain,created_at) VALUES(1,'Example','https://example.org','example.org','2026-01-01')")
            db.execute("INSERT INTO companies(id,icp_id,name,website,domain,created_at,master_company_id) VALUES(1,1,'Example','https://example.org','example.org','2026-01-01',1)")
            db.execute("INSERT INTO evidence_records(id,company_id,claim,excerpt,source_url,source_type,collected_at,status,confidence,verification) VALUES(7,1,'Product','Belt','https://example.org/products','official_website','2026-01-02','observed','low','unverified')")
        with tp.connect(self.path) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 37)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM evidence_icp_criteria').fetchone()[0], 0)
            self.assertEqual(tp.report(db, 1)['evidence'][0]['related_icp_criteria'], [])
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
        with sqlite3.connect(self.path + '.pre-evidence-criteria-v5.bak') as backup:
            self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0], 4)


if __name__ == '__main__':
    unittest.main()
