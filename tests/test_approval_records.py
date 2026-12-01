import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tradepilot as tp
from migrations.company_master_v1 import migrate as migrate_v1
from migrations.company_icp_v2 import migrate as migrate_v2
from migrations.prospect_candidates_v3 import migrate as migrate_v3
from migrations.evidence_category_v4 import migrate as migrate_v4
from migrations.evidence_criteria_v5 import migrate as migrate_v5
from migrations.evidence_dedupe_v6 import migrate as migrate_v6
from migrations.evidence_status_v7 import migrate as migrate_v7
from migrations.task_runs_v8 import migrate as migrate_v8
from migrations.skill_runs_v9 import migrate as migrate_v9
from migrations.workflow_events_v10 import migrate as migrate_v10


ICP = {'supplier': 'Factory', 'product': 'Belt', 'application': 'Conveying',
       'countries': ['Germany'], 'industries': ['Machinery'], 'roles': ['Buyer']}


class ApprovalRecords(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'approvals.db')

    def tearDown(self):
        self.tmp.cleanup()

    def test_candidate_promotion_has_one_approval_with_object_and_reviewer(self):
        with tp.connect(self.path) as db:
            icp = tp.icp_create(db, ICP)['icp_id']
            tp.approve_icp(db, icp, 'Alice')
            candidate = tp.candidate_add(db, icp, {'name': 'Example',
                'source_url': 'https://directory.example.org/example'})['candidate_id']
            verified = {'name': 'Example', 'website': 'https://example.org'}
            tp.candidate_promote(db, candidate, verified, 'Bob')
            tp.candidate_promote(db, candidate, verified, 'Bob')
            rows = db.execute('''SELECT object_type,object_id,decision,reviewer,created_at
                FROM approval_records WHERE object_type='candidate' ''').fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(tuple(rows[0])[:4], ('candidate', candidate, 'promoted', 'Bob'))
            self.assertTrue(rows[0]['created_at'])
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 26)

    def test_cli_approval_links_execution_task(self):
        with tp.connect(self.path) as db:
            icp = tp.icp_create(db, ICP)['icp_id']
        result = subprocess.run([sys.executable, str(Path(tp.__file__)), '--db', self.path,
                                 'icp-approve', str(icp), '--reviewer', 'Alice'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        with sqlite3.connect(self.path) as db:
            record = db.execute('''SELECT a.task_id,a.reviewer,a.created_at,t.task_type
                FROM approval_records AS a JOIN task_runs AS t USING(task_id)''').fetchone()
            self.assertEqual(record[1], 'Alice')
            self.assertTrue(record[2])
            self.assertEqual(record[3], 'cli.icp-approve')

    def test_old_approval_survives_upgrade(self):
        with sqlite3.connect(self.path) as db:
            db.row_factory = sqlite3.Row
            db.executescript(tp.SCHEMA)
            for migrate in (migrate_v1, migrate_v2, migrate_v3, migrate_v4, migrate_v5,
                            migrate_v6, migrate_v7, migrate_v8, migrate_v9, migrate_v10):
                migrate(db)
            db.execute("INSERT INTO approval_records(id,object_type,object_id,decision,reviewer,created_at) VALUES(77,'icp',3,'approved','Old reviewer','2026-01-01')")
        with tp.connect(self.path) as db:
            row = db.execute('SELECT id,reviewer,task_id FROM approval_records WHERE id=77').fetchone()
            self.assertEqual(tuple(row), (77, 'Old reviewer', None))
        with sqlite3.connect(self.path + '.pre-approval-records-v11.bak') as backup:
            self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0], 10)


if __name__ == '__main__':
    unittest.main()
