import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tradepilot as tp
from migrations.verify_legacy import verify


class LegacyVerification(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.before = Path(self.tmp.name) / 'before.db'
        self.after = Path(self.tmp.name) / 'after.db'
        with sqlite3.connect(self.before) as db:
            db.executescript(tp.SCHEMA)
            db.execute("INSERT INTO suppliers(id,name) VALUES(1,'Factory')")
            db.execute("INSERT INTO icp_profiles(id,supplier_id,version,data,status,created_at) VALUES(1,1,1,'{}','approved','2026-01-01')")
            db.execute("INSERT INTO companies(id,icp_id,name,country,website,domain,status,created_at) VALUES(5,1,'Example','DE','https://example.org','example.org','discovered','2026-01-01')")
            db.execute("INSERT INTO evidence_records(id,company_id,claim,excerpt,source_url,source_type,collected_at,status,confidence,verification) VALUES(7,5,'Products','Belt','https://example.org/products','official_website','2026-01-01','observed','low','unverified')")
        shutil.copyfile(self.before, self.after)
        with tp.connect(str(self.after)):
            pass

    def tearDown(self):
        self.tmp.cleanup()

    def test_migration_preserves_legacy_rows_and_links(self):
        result = verify(self.before, self.after)
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['tables']['companies']['identical'])
        self.assertTrue(result['tables']['evidence_records']['identical'])
        self.assertEqual(result['unlinked_companies'], 0)
        self.assertEqual(result['mismatched_matches'], 0)

    def test_changed_legacy_record_is_reported(self):
        with sqlite3.connect(self.after) as db:
            db.execute("UPDATE companies SET name='Changed' WHERE id=5")
        result = verify(self.before, self.after)
        self.assertFalse(result['ok'])
        self.assertFalse(result['tables']['companies']['identical'])

    def test_historical_domain_aliases_are_flagged_for_review(self):
        legacy = Path(self.tmp.name) / 'aliases-before.db'
        migrated = Path(self.tmp.name) / 'aliases-after.db'
        shutil.copyfile(self.before, legacy)
        with sqlite3.connect(legacy) as db:
            db.execute("INSERT INTO companies(id,icp_id,name,country,website,domain,status,created_at) VALUES(6,1,'Example Alias','DE','https://www.example.org','www.example.org','discovered','2026-01-02')")
        shutil.copyfile(legacy, migrated)
        with tp.connect(str(migrated)):
            pass
        result = verify(legacy, migrated)
        self.assertEqual(result['normalized_domain_alias_groups'], 1)
        self.assertFalse(result['ok'])


if __name__ == '__main__':
    unittest.main()
