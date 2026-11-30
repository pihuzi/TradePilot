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
from migrations.evidence_dedupe_v6 import migrate as migrate_v6


ICP = {'supplier': 'Factory', 'product': 'Belt', 'application': 'Conveying',
       'countries': ['Germany'], 'industries': ['Machinery'], 'roles': ['Buyer']}


class EvidenceStatus(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'test.db')

    def tearDown(self):
        self.tmp.cleanup()

    def test_four_statuses_survive_same_source_and_only_observed_scores(self):
        with tp.connect(self.path) as db:
            icp = tp.icp_create(db, ICP)['icp_id']
            tp.approve_icp(db, icp, 'Alice')
            cid = tp.discover(db, icp, [{'name': 'Example', 'website': 'https://example.org',
                'source_url': 'https://directory.example.org/example',
                'country': 'Germany', 'industry': 'Machinery'}])[0]['company_id']
            item = {'claim': 'Product', 'excerpt': 'Industrial belts',
                    'source_url': 'https://example.org/products',
                    'source_type': 'official_website'}
            evidence = {status: tp.add_evidence(db, cid, {**item, 'status': status})
                        for status in ('inferred', 'unknown', 'contradicted', 'observed')}
            self.assertEqual(len({e['evidence_id'] for e in evidence.values()}), 4)
            self.assertEqual({e['evidence_status'] for e in tp.list_evidence(db, cid)
                              if e['source_type'] == 'official_website'}, set(evidence))
            for status in ('inferred', 'unknown', 'contradicted'):
                with self.assertRaises(ValueError):
                    tp.verify_evidence(db, evidence[status]['evidence_id'], 'Alice')
            tp.verify_evidence(db, evidence['observed']['evidence_id'], 'Alice')
            assessment = tp.assess(db, cid)
            self.assertEqual(assessment['score'], 0)
            self.assertEqual(assessment['evidence_confidence'], 50)
            self.assertEqual(tp.add_evidence(db, cid, {**item, 'status': 'observed'})['evidence_id'],
                             evidence['observed']['evidence_id'])

    def test_v6_migration_preserves_evidence_ids_and_criteria_links(self):
        with sqlite3.connect(self.path) as db:
            db.row_factory = sqlite3.Row
            db.executescript(tp.SCHEMA)
            for migration in (migrate_v1, migrate_v2, migrate_v3, migrate_v4, migrate_v5, migrate_v6):
                migration(db)
            db.execute("INSERT INTO suppliers(id,name) VALUES(1,'Factory')")
            db.execute('INSERT INTO icp_profiles(id,supplier_id,version,data,status,created_at) VALUES(1,1,1,?,?,?)',
                       (json.dumps(ICP), 'approved', '2026-01-01'))
            db.execute("INSERT INTO company_master(id,name,website,domain,created_at) VALUES(1,'Example','https://example.org','example.org','2026-01-01')")
            db.execute("INSERT INTO companies(id,icp_id,name,website,domain,created_at,master_company_id) VALUES(1,1,'Example','https://example.org','example.org','2026-01-01',1)")
            db.execute("INSERT INTO evidence_records(id,company_id,claim,excerpt,source_url,source_type,collected_at,status,confidence,verification,evidence_category,content_hash,source_url_key) VALUES(7,1,'Product','Belt','https://example.org/products','official_website','2026-01-02','inferred','low','unverified','product','hash','https://example.org/products')")
            db.execute("INSERT INTO evidence_icp_criteria(evidence_id,icp_id,criterion_key,criterion_value) VALUES(7,1,'product','Belt')")
        with tp.connect(self.path) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 21)
            self.assertEqual(db.execute('SELECT status FROM evidence_records WHERE id=7').fetchone()[0], 'inferred')
            self.assertEqual(db.execute('SELECT evidence_id FROM evidence_icp_criteria').fetchone()[0], 7)
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
        with sqlite3.connect(self.path + '.pre-evidence-status-v7.bak') as backup:
            self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0], 6)


if __name__ == '__main__':
    unittest.main()
