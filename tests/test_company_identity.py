import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tradepilot as tp


ICP = {'supplier': 'Factory', 'product': 'Industrial belt', 'application': 'Conveying',
       'countries': ['Germany'], 'industries': ['Machinery'], 'roles': ['Procurement']}


class CompanyIdentity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = tp.connect(str(Path(self.tmp.name) / 'test.db'))
        self.icp = tp.icp_create(self.db, ICP)['icp_id']
        tp.approve_icp(self.db, self.icp, 'Alice')

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_domain_name_and_country_are_normalized_at_discovery(self):
        source = 'https://directory.example.org/ex'
        first = tp.discover(self.db, self.icp, [{'name': '  Example\u3000 GmbH  ',
            'website': ' https://WWW.Example.org./products ', 'source_url': source,
            'country': '  Germany  '}])[0]
        second = tp.discover(self.db, self.icp, [{'name': 'Example GmbH',
            'website': 'https://example.org', 'source_url': source,
            'country': 'Germany'}])[0]
        self.assertEqual(first['company_id'], second['company_id'])
        self.assertEqual(first['domain'], 'example.org')
        company = self.db.execute('SELECT name,country,domain FROM company_master').fetchone()
        self.assertEqual(tuple(company), ('Example GmbH', 'Germany', 'example.org'))
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM company_icp_matches').fetchone()[0], 1)

    def test_same_name_and_country_on_different_domains_remain_separate(self):
        source = 'https://directory.example.org/ex'
        for host in ('one.example', 'two.example'):
            tp.discover(self.db, self.icp, [{'name': 'Example GmbH',
                'website': f'https://{host}', 'source_url': source, 'country': 'Germany'}])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM company_master').fetchone()[0], 2)

    def test_international_domain_has_stable_ascii_key(self):
        self.assertEqual(tp.domain('https://www.bücher.de./products'), 'xn--bcher-kva.de')


if __name__ == '__main__':
    unittest.main()
