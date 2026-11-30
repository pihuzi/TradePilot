"""S3-06: normalize Provider records consistently before candidate matching."""

import unittest

from domain.candidate_identity import normalize_candidate
from tests.skill_scenario_fixture import SkillScenario


class CandidateNormalizerTests(unittest.TestCase):
    def test_unicode_name_domain_country_and_source_are_normalized(self):
        raw = {'name': '  Ａｃｍｅ   GmbH ', 'website': 'https://WWW.Example.ORG./products',
               'country': ' de ', 'source_type': 'directory',
               'source_url': ' https://directory.example.org/list ',
               'discovery_reason': '  Industry listing  '}
        value = normalize_candidate(raw)
        self.assertEqual(value['name'], 'Acme GmbH')
        self.assertEqual(value['domain'], 'example.org')
        self.assertEqual(value['country'], 'DE')
        self.assertEqual(value['source_url'], 'https://directory.example.org/list')
        self.assertEqual(value['discovery_reason'], 'Industry listing')
        self.assertEqual(value['raw'], raw)

    def test_missing_website_keeps_domain_unknown(self):
        value = normalize_candidate({'name': 'Acme GmbH', 'source_type': 'search',
            'source_url': 'https://search.example.org/acme',
            'discovery_reason': 'Found by search'})
        self.assertIsNone(value['domain'])
        self.assertIsNone(value['country'])

    def test_missing_source_is_rejected(self):
        with self.assertRaises(ValueError):
            normalize_candidate({'name': 'Acme GmbH', 'source_type': 'search',
                                 'discovery_reason': 'Found by search'})


class CandidateNormalizerIntegration(SkillScenario):
    def test_two_website_variants_merge_across_providers(self):
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=self.icp(),
            sources=[{'type': 'directory', 'items': [{'name': 'Ａｃｍｅ GmbH',
                'website': 'https://www.example.org/products',
                'country': ' de ', 'source_url': 'https://directory.example.org/a',
                'discovery_reason': 'Listed'}]},
                {'type': 'search_results', 'items': [{'name': 'Acme GmbH',
                'website': 'https://example.org', 'country': 'DE',
                'source_url': 'https://search.example.org/a',
                'discovery_reason': 'Found'}]}])
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(len(result['data']['candidates']), 1)
        self.assertEqual(result['data']['candidates'][0]['domain'], 'example.org')


if __name__ == '__main__':
    unittest.main()
