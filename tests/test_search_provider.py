"""S3-02: ICP search combinations and bounded RSS candidate extraction."""

import unittest
from unittest.mock import patch

from providers.search import build_search_queries
from providers.discovery import BingSearchProvider


class SearchProviderTests(unittest.TestCase):
    def test_product_country_industry_and_company_type_create_queries(self):
        profile = {'product': 'PU belt', 'countries': ['Germany', 'France'],
                   'industries': ['Machinery', 'Packaging'],
                   'company_types': ['manufacturer', 'distributor']}
        queries = build_search_queries(profile)
        self.assertEqual(len(queries), 8)
        self.assertIn('"PU belt" "Germany" "Machinery" "manufacturer" company', queries)
        self.assertIn('"PU belt" "France" "Packaging" "distributor" company', queries)

    def test_bing_uses_each_query_and_returns_provenance(self):
        xml = '''<rss><channel><item><title>Example GmbH</title>
            <link>https://example.org</link><description>Conveyor manufacturer</description>
            </item></channel></rss>'''
        provider = BingSearchProvider()
        with patch('providers.discovery.search_rss', return_value=xml) as search:
            items = provider.search('first query', {'queries': ['first query', 'second query'],
                'countries': ['Germany'], 'industries': ['Machinery']}, 2)
        self.assertEqual(search.call_count, 2)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]['source_type'], 'search')
        self.assertEqual(items[0]['source_url'], 'https://example.org')
        self.assertIn('first query', items[0]['discovery_reason'])

    def test_bing_rejects_malformed_rss_without_candidates(self):
        provider = BingSearchProvider()
        with patch('providers.discovery.search_rss', return_value='<rss>'):
            with self.assertRaises(ValueError):
                provider.search('query', {'queries': ['query']}, 3)

    def test_strategy_caps_large_combinations_and_rejects_empty_product(self):
        profile = {'product': 'Belt', 'countries': ['DE', 'FR', 'US', 'GB', 'CA'],
                   'industries': ['Machinery', 'Packaging', 'Mining', 'Food', 'Textile'],
                   'company_types': ['manufacturer', 'distributor']}
        self.assertEqual(len(build_search_queries(profile)), 20)
        with self.assertRaises(ValueError):
            build_search_queries({**profile, 'product': ''})


if __name__ == '__main__':
    unittest.main()
