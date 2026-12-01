"""S4-18: provider yield uses actual outcomes and a sample floor."""

from services.core import candidate_add
from services.source_quality import provider_effectiveness
from tests.skill_scenario_fixture import SkillScenario


class ProviderEffectivenessTests(SkillScenario):
    def test_low_quality_flag_requires_five_candidates(self):
        icp_id = self.icp()
        for index in range(5):
            candidate = candidate_add(self.db, icp_id, {'name': f'Example {index}',
                'source_url': f'https://directory.example.org/{index}'})
            self.db.execute('''INSERT INTO candidate_sources
                (candidate_id,provider,source_type,source_url,discovery_reason,discovered_at)
                VALUES(?,?,?,?,?,?)''', (candidate['candidate_id'], 'directory_a',
                    'directory', f'https://directory.example.org/{index}',
                    'listing', '2026-12-01T00:00:00Z'))
        one = candidate_add(self.db, icp_id, {'name': 'Single',
            'source_url': 'https://search.example.org/single'})
        self.db.execute('''INSERT INTO candidate_sources
            (candidate_id,provider,source_type,source_url,discovery_reason,discovered_at)
            VALUES(?,?,?,?,?,?)''', (one['candidate_id'], 'search_b', 'search',
                'https://search.example.org/single', 'hit', '2026-12-01T00:00:00Z'))
        results = {item['provider']: item for item in provider_effectiveness(self.db, icp_id)}
        self.assertEqual(results['directory_a']['qualified_rate'], 0.0)
        self.assertTrue(results['directory_a']['low_quality_flag'])
        self.assertFalse(results['search_b']['low_quality_flag'])
        self.assertEqual(results['search_b']['assessment'], 'sample_insufficient')
        report = self.invoke('05-acquisition-intelligence', 'report-acquisition', icp_id=icp_id)
        self.assertEqual(report['status'], 'completed')
        self.assertEqual(report['data']['provider_effectiveness'],
                         provider_effectiveness(self.db, icp_id))


if __name__ == '__main__':
    import unittest
    unittest.main()
