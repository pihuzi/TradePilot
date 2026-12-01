import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tradepilot as tp


ICP = {'supplier': 'Factory', 'product': 'Belt', 'application': 'Conveying',
       'countries': ['Germany'], 'industries': ['Machinery'], 'roles': ['Buyer']}


class WorkflowEvents(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'events.db')

    def tearDown(self):
        self.tmp.cleanup()

    def test_status_changes_are_ordered_and_repeat_assess_is_not_an_event(self):
        with tp.connect(self.path) as db:
            icp = tp.icp_create(db, ICP)['icp_id']
            tp.approve_icp(db, icp, 'Alice')
            company = tp.discover(db, icp, [{'name': 'Example', 'website': 'https://example.org',
                'source_url': 'https://example.org/about', 'country': 'Germany',
                'industry': 'Machinery'}])[0]['company_id']
            evidence = tp.add_evidence(db, company, {'claim': 'Product',
                'excerpt': 'We manufacture belts for conveying', 'source_url': 'https://example.org/products',
                'source_type': 'official_website', 'related_icp_criteria': [
                    {'key': 'product', 'value': 'Belt'},
                    {'key': 'application', 'value': 'Conveying'},
                    {'key': 'company_types', 'value': 'manufacturer'}]})
            tp.verify_evidence(db, evidence['evidence_id'], 'Alice')
            tp.verify_evidence(db, evidence['evidence_id'], 'Alice')
            tp.assess(db, company)
            tp.assess(db, company)
            tp.qualify(db, company, 'Alice', 'qualified')
            events = db.execute('''SELECT object_type,object_id,previous_status,new_status
                FROM workflow_events ORDER BY id''').fetchall()
            self.assertIn(('icp', icp, 'draft', 'approved'), [tuple(e) for e in events])
            self.assertIn(('evidence', evidence['evidence_id'], 'unverified', 'verified'),
                          [tuple(e) for e in events])
            self.assertEqual(len([e for e in events if e['object_type'] == 'evidence']), 1)
            company_events = [tuple(e) for e in events if e['object_type'] == 'company']
            self.assertEqual(company_events, [('company', company, None, 'discovered'),
                                              ('company', company, 'discovered', 'pending_review'),
                                              ('company', company, 'pending_review', 'qualified')])
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 29)

    def test_cli_approval_event_links_to_task(self):
        with tp.connect(self.path) as db:
            icp = tp.icp_create(db, ICP)['icp_id']
        result = subprocess.run([sys.executable, str(Path(tp.__file__)), '--db', self.path,
                                 'icp-approve', str(icp), '--reviewer', 'Alice'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        with sqlite3.connect(self.path) as db:
            rec = db.execute('''SELECT e.task_id,e.previous_status,e.new_status,t.task_type
                FROM workflow_events AS e JOIN task_runs AS t USING(task_id)''').fetchone()
            self.assertEqual(rec[1:], ('draft', 'approved', 'cli.icp-approve'))

    def test_duplicate_candidate_does_not_emit_second_creation_event(self):
        with tp.connect(self.path) as db:
            icp = tp.icp_create(db, ICP)['icp_id']
            item = {'name': 'Example', 'source_url': 'https://directory.example.org/example'}
            candidate = tp.candidate_add(db, icp, item)
            tp.candidate_add(db, icp, item)
            events = db.execute('''SELECT previous_status,new_status FROM workflow_events
                WHERE object_type='candidate' AND object_id=?''',
                (candidate['candidate_id'],)).fetchall()
            self.assertEqual([tuple(row) for row in events], [(None, 'unverified')])


if __name__ == '__main__':
    unittest.main()
