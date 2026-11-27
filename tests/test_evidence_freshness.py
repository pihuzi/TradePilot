import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tradepilot as tp
from evidence_service import freshness_of


class EvidenceFreshness(unittest.TestCase):
    def test_published_and_collected_times_have_distinct_meanings(self):
        as_of = datetime(2026, 11, 27, tzinfo=timezone.utc)
        old = {'published_at': '2024-01-01T00:00:00Z',
               'collected_at': '2026-11-26T00:00:00+00:00'}
        self.assertEqual(freshness_of(old, as_of=as_of, max_age_days=365),
                         {'freshness_status': 'stale', 'evidence_age_days': 1061})
        self.assertEqual(freshness_of({'published_at': None,
            'collected_at': old['collected_at']}, as_of=as_of),
            {'freshness_status': 'unknown', 'evidence_age_days': None})

    def test_recent_publication_is_current(self):
        as_of = datetime(2026, 11, 27, tzinfo=timezone.utc)
        self.assertEqual(freshness_of({'published_at': '2026-11-26T00:00:00Z',
            'collected_at': '2026-11-27T00:00:00Z'}, as_of=as_of)['freshness_status'],
            'current')

    def test_new_evidence_rejects_ambiguous_publication_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            with tp.connect(str(Path(tmp) / 'test.db')) as db:
                icp = tp.icp_create(db, {'supplier': 'Factory', 'product': 'Belt',
                    'application': 'Conveying', 'countries': ['Germany'],
                    'industries': ['Machinery'], 'roles': ['Buyer']})['icp_id']
                tp.approve_icp(db, icp, 'Alice')
                company_id = tp.discover(db, icp, [{'name': 'Example',
                    'website': 'https://example.org',
                    'source_url': 'https://directory.example.org/example'}])[0]['company_id']
                for invalid in ('2026-01-01', 'not-a-time', '2099-01-01T00:00:00Z'):
                    with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                        tp.add_evidence(db, company_id, {'claim': 'Product',
                            'excerpt': invalid, 'source_url': 'https://example.org/products',
                            'published_at': invalid})


if __name__ == '__main__':
    unittest.main()
