import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tradepilot as tp


class EvidenceContract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = tp.connect(str(Path(self.tmp.name) / 'test.db'))
        icp = tp.icp_create(self.db, {'supplier': 'Factory', 'product': 'Belt',
            'application': 'Conveying', 'countries': ['Germany'],
            'industries': ['Machinery'], 'roles': ['Buyer']})['icp_id']
        tp.approve_icp(self.db, icp, 'Alice')
        self.company_id = tp.discover(self.db, icp, [{'name': 'Example',
            'website': 'https://example.org',
            'source_url': 'https://directory.example.org/example'}])[0]['company_id']

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_add_and_report_share_canonical_evidence_fields(self):
        created = tp.add_evidence(self.db, self.company_id, {
            'claim': 'Products include belts', 'excerpt': 'Industrial belts',
            'source_url': 'https://example.org/products',
            'source_type': 'official_website', 'published_at': '2026-01-01T00:00:00Z'})
        self.db.commit()
        reported = next(e for e in tp.report(self.db, self.company_id)['evidence']
                        if e['evidence_id'] == created['evidence_id'])
        for key in ('evidence_id', 'company_id', 'source_type', 'source_url',
                    'claim', 'evidence_content', 'evidence_status',
                    'published_at', 'collected_at', 'verification_status'):
            self.assertEqual(created[key], reported[key])
        self.assertEqual(created['evidence_content'], 'Industrial belts')
        self.assertEqual(created['evidence_status'], 'observed')
        self.assertEqual(created['verification_status'], 'unverified')
        self.assertEqual(created['id'], created['evidence_id'])
        self.assertEqual(created['excerpt'], created['evidence_content'])

    def test_duplicate_add_returns_same_evidence_record(self):
        item = {'claim': 'Products include belts', 'excerpt': 'Industrial belts',
                'source_url': 'https://example.org/products'}
        first = tp.add_evidence(self.db, self.company_id, item)
        second = tp.add_evidence(self.db, self.company_id, item)
        self.assertEqual(first['evidence_id'], second['evidence_id'])

    def test_cli_add_preserves_recorded_status_and_returns_evidence(self):
        data_path = Path(self.tmp.name) / 'evidence.json'
        data_path.write_text(json.dumps({'claim': 'Products include belts',
            'excerpt': 'Industrial belts', 'source_url': 'https://example.org/products'}),
            encoding='utf-8')
        db_path = Path(self.tmp.name) / 'test.db'
        result = subprocess.run([sys.executable, str(Path(tp.__file__)), '--db',
            str(db_path), 'evidence-add', str(self.company_id), str(data_path)],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload['status'], 'recorded')
        self.assertEqual(payload['evidence']['evidence_content'], 'Industrial belts')


if __name__ == '__main__':
    unittest.main()
