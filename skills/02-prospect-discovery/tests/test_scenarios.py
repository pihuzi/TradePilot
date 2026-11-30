from tests.skill_scenario_fixture import SkillScenario


class DiscoveryScenarios(SkillScenario):
    def test_unified_interface_accepts_two_source_types(self):
        identifier = self.icp()
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=identifier,
            sources=[{'type': 'directory', 'items': [{'name': 'Example GmbH',
                'website': 'https://example.org', 'source_url': 'https://directory.example.org/1',
                'discovery_reason': 'Industry listing'}]},
                {'type': 'search_results', 'items': [{'name': 'Example GmbH',
                'website': 'https://example.org', 'source_url': 'https://search.example.org/1',
                'discovery_reason': 'Product result'}]}])
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(len(result['data']['candidates']), 1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM candidate_sources').fetchone()[0], 2)

    def test_two_providers_merge_candidate_and_preserve_both_sources(self):
        from providers.discovery import DirectoryProvider, SearchResultProvider, discover_from_providers
        identifier = self.icp()
        providers = [DirectoryProvider([{'name': 'Example GmbH', 'website': 'https://example.org',
            'country': 'Germany', 'source_url': 'https://directory.example.org/example',
            'discovery_reason': 'Industrial machinery listing'}]),
            SearchResultProvider([{'name': 'EXAMPLE GmbH', 'website': 'https://example.org/products',
            'country': 'Germany', 'source_url': 'https://search.example.org/result',
            'discovery_reason': 'Conveying product result'}])]
        result = discover_from_providers(self.db, identifier, providers)
        self.assertEqual(len(result['candidates']), 1)
        candidate_id = result['candidates'][0]['candidate_id']
        sources = self.db.execute('SELECT source_type,source_url,discovery_reason FROM candidate_sources WHERE candidate_id=? ORDER BY source_type', (candidate_id,)).fetchall()
        self.assertEqual(len(sources), 2)
        self.assertEqual({row[0] for row in sources}, {'directory', 'search'})
        self.assertEqual(self.db.execute('SELECT count(*) FROM companies').fetchone()[0], 0)

    def test_normal_records_candidate_with_source(self):
        identifier = self.icp()
        result = self.invoke('02-prospect-discovery', 'candidate-add', icp_id=identifier,
            candidate={'name': 'Example GmbH', 'source_url': 'https://example.org/directory'})
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['data']['status'], 'unverified')

    def test_exception_blocks_discovery_before_approval(self):
        identifier = self.icp(approved=False)
        result = self.invoke('02-prospect-discovery', 'discover', icp_id=identifier, candidates=[])
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(self.db.execute('SELECT count(*) FROM companies').fetchone()[0], 0)

    def test_boundary_duplicate_candidate_is_idempotent(self):
        identifier = self.icp()
        candidate = {'name': 'Example GmbH', 'source_url': 'https://example.org/directory'}
        first = self.invoke('02-prospect-discovery', 'candidate-add', icp_id=identifier,
                            candidate=candidate)
        second = self.invoke('02-prospect-discovery', 'candidate-add', icp_id=identifier,
                             candidate=candidate)
        self.assertEqual(first['data']['candidate_id'], second['data']['candidate_id'])
        self.assertEqual(self.db.execute('SELECT count(*) FROM prospect_candidates').fetchone()[0], 1)
