"""S3-03: directory, association and exhibition imports retain provenance."""

import unittest

from providers.directory import DirectoryProvider
from tests.skill_scenario_fixture import SkillScenario


class DirectoryProviderTests(unittest.TestCase):
    def test_filters_known_country_and_industry_and_enforces_limit(self):
        items = [
            {'name': 'A GmbH', 'country': 'Germany', 'industry': 'Machinery',
             'source_url': 'https://association.example.org/a', 'discovery_reason': 'Member'},
            {'name': 'B Ltd', 'country': 'France', 'industry': 'Machinery',
             'source_url': 'https://association.example.org/b', 'discovery_reason': 'Member'},
            {'name': 'C GmbH', 'country': 'Germany', 'industry': 'Machinery',
             'source_url': 'https://association.example.org/c', 'discovery_reason': 'Member'},
        ]
        provider = DirectoryProvider(items, directory_kind='association')
        result = provider.search('PU belt', {'countries': ['Germany'],
                                             'industries': ['Machinery']}, 1)
        self.assertEqual([item['name'] for item in result], ['A GmbH'])
        self.assertEqual(result[0]['source_type'], 'directory')
        self.assertEqual(provider.name, 'association_import')

    def test_invalid_url_is_rejected_before_any_candidate_is_saved(self):
        provider = DirectoryProvider([{'name': 'A GmbH',
            'source_url': 'not-a-url', 'discovery_reason': 'Exhibitor'}],
            directory_kind='exhibition')
        with self.assertRaises(ValueError):
            provider.search('PU belt', {'countries': ['Germany']}, 10)

    def test_unknown_directory_kind_is_a_provider_error(self):
        with self.assertRaises(ValueError):
            DirectoryProvider([], directory_kind=['exhibition'])


class DirectorySkillTests(SkillScenario):
    def test_exhibition_source_is_stored_as_distinct_provider(self):
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=self.icp(),
            sources=[{'type': 'directory', 'directory_kind': 'exhibition',
                      'items': [{'name': 'Exhibitor GmbH', 'country': 'Germany',
                                 'source_url': 'https://fair.example.org/exhibitors/1',
                                 'discovery_reason': 'Industrial fair exhibitor'}]}])
        self.assertEqual(result['status'], 'completed')
        row = self.db.execute('SELECT provider,source_url FROM candidate_sources').fetchone()
        self.assertEqual(tuple(row), ('exhibition_import', 'https://fair.example.org/exhibitors/1'))


if __name__ == '__main__':
    unittest.main()
