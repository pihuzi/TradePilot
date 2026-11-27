import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tradepilot as tp


ICP = {'supplier': 'Factory', 'product': 'Belt', 'application': 'Conveying',
       'countries': ['Germany'], 'industries': ['Machinery'], 'roles': ['Buyer']}
SOURCE = {'name': 'Unverified directory title', 'source_url': 'https://directory.example.org/list'}
VERIFIED = {'name': 'Example GmbH', 'website': 'https://example.org',
            'source_url': 'https://directory.example.org/list', 'country': 'Germany'}


class ProspectCandidates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'test.db')
        self.db = tp.connect(self.path)
        self.icp = tp.icp_create(self.db, ICP)['icp_id']

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_candidate_stays_outside_company_tables_until_reviewed(self):
        tp.approve_icp(self.db, self.icp, 'Alice')
        candidate = tp.candidate_add(self.db, self.icp, SOURCE)
        self.assertEqual(candidate['status'], 'unverified')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM companies').fetchone()[0], 0)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM company_master').fetchone()[0], 0)
        with self.assertRaises(ValueError):
            tp.candidate_promote(self.db, candidate['candidate_id'], VERIFIED, '')
        result = tp.candidate_promote(self.db, candidate['candidate_id'], VERIFIED, 'Alice')
        self.assertEqual(result['status'], 'promoted')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM companies').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM company_icp_matches').fetchone()[0], 1)
        self.assertEqual(tp.candidate_promote(self.db, candidate['candidate_id'], VERIFIED, 'Alice')['company_id'], result['company_id'])

    def test_draft_icp_cannot_promote_candidate(self):
        candidate = tp.candidate_add(self.db, self.icp, SOURCE)
        with self.assertRaises(ValueError):
            tp.candidate_promote(self.db, candidate['candidate_id'], VERIFIED, 'Alice')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM companies').fetchone()[0], 0)

    def test_failed_promotion_rolls_back_company_insert(self):
        tp.approve_icp(self.db, self.icp, 'Alice')
        candidate = tp.candidate_add(self.db, self.icp, SOURCE)
        self.db.execute('''CREATE TRIGGER block_candidate_promotion BEFORE UPDATE ON prospect_candidates
            WHEN NEW.status='promoted' BEGIN SELECT RAISE(ABORT, 'blocked'); END''')
        with self.assertRaises(sqlite3.IntegrityError):
            tp.candidate_promote(self.db, candidate['candidate_id'], VERIFIED, 'Alice')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM companies').fetchone()[0], 0)
        self.assertEqual(self.db.execute('SELECT status FROM prospect_candidates').fetchone()[0], 'unverified')

    def test_promoted_state_requires_company_and_reviewer(self):
        candidate = tp.candidate_add(self.db, self.icp, SOURCE)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE prospect_candidates SET status='promoted' WHERE id=?",
                            (candidate['candidate_id'],))

    def test_cli_candidate_review_flow(self):
        tp.approve_icp(self.db, self.icp, 'Alice')
        source_file = Path(self.tmp.name) / 'source.json'
        verified_file = Path(self.tmp.name) / 'verified.json'
        source_file.write_text(json.dumps(SOURCE), encoding='utf-8')
        verified_file.write_text(json.dumps(VERIFIED), encoding='utf-8')
        cli = [sys.executable, str(Path(tp.__file__)), '--db', self.path]

        def call(*args):
            run = subprocess.run([*cli, *map(str, args)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            return json.loads(run.stdout)

        candidate = call('candidate-add', self.icp, source_file)
        self.assertEqual(candidate['status'], 'unverified')
        listed = call('candidate-list', self.icp)
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]['id'], candidate['candidate_id'])
        promoted = call('candidate-promote', candidate['candidate_id'], verified_file,
                        '--reviewer', 'Alice')
        self.assertEqual(promoted['status'], 'promoted')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM companies').fetchone()[0], 1)


if __name__ == '__main__':
    unittest.main()
