"""S3-07: domain identity wins; ambiguous names stay separate."""

from tests.skill_scenario_fixture import SkillScenario


class CandidateDedupeTests(SkillScenario):
    def source(self, name, source_url, website=None, country='Germany'):
        return {'name': name, 'website': website, 'country': country,
                'source_url': source_url, 'discovery_reason': 'Public listing'}

    def discover(self, icp_id, items):
        return self.invoke('02-prospect-discovery', 'discover-sources', icp_id=icp_id,
            sources=[{'type': 'directory', 'items': items}])

    def test_same_domain_merges_despite_name_variation(self):
        icp_id = self.icp()
        result = self.discover(icp_id, [
            self.source('Example GmbH', 'https://directory.example.org/a', 'https://www.example.org'),
            self.source('Example Industrial', 'https://directory.example.org/b', 'https://example.org/products')])
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(self.db.execute('SELECT count(*) FROM prospect_candidates').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM candidate_sources').fetchone()[0], 2)

    def test_same_name_country_with_different_domains_remains_two_candidates(self):
        icp_id = self.icp()
        result = self.discover(icp_id, [
            self.source('Atlas Ltd', 'https://directory.example.org/atlas-1', 'https://atlas-one.example.org'),
            self.source('Atlas Ltd', 'https://directory.example.org/atlas-2', 'https://atlas-two.example.org')])
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(self.db.execute('SELECT count(*) FROM prospect_candidates').fetchone()[0], 2)

    def test_no_domain_ambiguous_name_does_not_choose_first_candidate(self):
        icp_id = self.icp()
        self.discover(icp_id, [
            self.source('Atlas Ltd', 'https://directory.example.org/atlas-1', 'https://atlas-one.example.org'),
            self.source('Atlas Ltd', 'https://directory.example.org/atlas-2', 'https://atlas-two.example.org')])
        result = self.discover(icp_id, [self.source('Atlas Ltd',
            'https://directory.example.org/atlas-unknown', country='DE')])
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(self.db.execute('SELECT count(*) FROM prospect_candidates').fetchone()[0], 3)

    def test_unique_name_and_equivalent_country_can_merge_without_domain(self):
        icp_id = self.icp()
        self.discover(icp_id, [self.source('Atlas Ltd',
            'https://directory.example.org/atlas-1', country='Germany')])
        self.discover(icp_id, [self.source('Atlas Ltd',
            'https://directory.example.org/atlas-2', country='DE')])
        self.assertEqual(self.db.execute('SELECT count(*) FROM prospect_candidates').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM candidate_sources').fetchone()[0], 2)

    def test_sourced_website_enriches_unique_unknown_domain_candidate(self):
        icp_id = self.icp()
        self.discover(icp_id, [self.source('Atlas Ltd',
            'https://directory.example.org/atlas-1')])
        self.discover(icp_id, [self.source('Atlas Ltd',
            'https://directory.example.org/atlas-2', 'https://atlas.example.org')])
        self.assertEqual(self.db.execute('SELECT count(*) FROM prospect_candidates').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT website FROM prospect_candidates').fetchone()[0],
                         'https://atlas.example.org')


if __name__ == '__main__':
    import unittest
    unittest.main()
