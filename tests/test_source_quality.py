"""S3-09: source provenance tiers do not imply verified business fit."""

from tests.skill_scenario_fixture import SkillScenario


class SourceQualityTests(SkillScenario):
    def test_company_domain_source_outweighs_aggregator_with_equal_hits(self):
        from services.source_quality import source_quality
        icp_id = self.icp()
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=icp_id,
            sources=[{'type': 'search_results', 'items': [
                {'name': 'Official GmbH', 'website': 'https://official.example.org',
                 'source_url': 'https://official.example.org/products',
                 'discovery_reason': 'Product page'},
                {'name': 'Aggregator Ltd', 'website': 'https://aggregator-company.example.org',
                 'source_url': 'https://listing.example.net/aggregator',
                 'discovery_reason': 'Search listing'}]}])
        self.assertEqual(result['status'], 'completed')
        rows = source_quality(self.db, icp_id)
        self.assertEqual({row['quality_tier'] for row in rows},
                         {'company_domain_match', 'aggregator'})
        by_tier = {row['quality_tier']: row for row in rows}
        self.assertEqual(by_tier['company_domain_match']['candidates'], 1)
        self.assertEqual(by_tier['aggregator']['candidates'], 1)
        self.assertGreater(by_tier['company_domain_match']['source_weight'],
                           by_tier['aggregator']['source_weight'])
        self.assertEqual(by_tier['company_domain_match']['qualified'], 0)

    def test_acquisition_report_exposes_quality_with_actual_yield(self):
        icp_id = self.icp()
        self.invoke('02-prospect-discovery', 'discover-sources', icp_id=icp_id,
            sources=[{'type': 'directory', 'directory_kind': 'association',
                      'items': [{'name': 'Member GmbH', 'source_url':
                          'https://association.example.org/member',
                          'discovery_reason': 'Member listing'}]}])
        report = self.invoke('05-acquisition-intelligence', 'report-acquisition', icp_id=icp_id)
        self.assertEqual(report['status'], 'completed')
        source = report['data']['source_quality'][0]
        self.assertEqual(source['quality_tier'], 'curated_directory')
        self.assertEqual(source['candidates'], 1)
        self.assertEqual(source['qualified'], 0)
        self.assertEqual(source['qualified_rate'], 0.0)


if __name__ == '__main__':
    import unittest
    unittest.main()
