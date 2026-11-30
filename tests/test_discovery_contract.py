"""S3-01: a registered Provider participates without Skill dispatch edits."""

from tests.skill_scenario_fixture import SkillScenario


class DiscoveryContractTests(SkillScenario):
    def test_registered_provider_runs_through_skill_and_records_provenance(self):
        from providers.discovery_contract import DiscoveryProvider, register_provider

        class PartnerProvider(DiscoveryProvider):
            name = 'partner_directory'
            source_type = 'directory'

            def search(self, query, filters, limit):
                if 'Germany' not in filters['countries']:
                    return []
                return [{'name': 'Partner GmbH', 'website': 'https://partner.example.org',
                         'country': 'Germany', 'source_type': 'directory',
                         'source_url': 'https://directory.example.org/partner',
                         'discovery_reason': 'Industry association member'}][:limit]

        register_provider('partner_test', lambda source: PartnerProvider())
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=self.icp(),
                             sources=[{'type': 'partner_test'}])
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(len(result['data']['candidates']), 1)
        source = self.db.execute('''SELECT provider,source_type,source_url
            FROM candidate_sources''').fetchone()
        self.assertEqual(tuple(source), ('partner_directory', 'directory',
                                          'https://directory.example.org/partner'))

    def test_malformed_provider_result_creates_no_candidate(self):
        from providers.discovery_contract import DiscoveryProvider, register_provider

        class BrokenProvider(DiscoveryProvider):
            name = 'broken'
            source_type = 'directory'

            def search(self, query, filters, limit):
                return [{'name': 'Incomplete GmbH', 'source_url': 'https://example.org'}]

        register_provider('broken_test', lambda source: BrokenProvider())
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=self.icp(),
                             sources=[{'type': 'broken_test'}])
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['error']['code'], 'INVALID_RESULT')
        self.assertEqual(self.db.execute('SELECT count(*) FROM prospect_candidates').fetchone()[0], 0)

    def test_unknown_provider_returns_stable_error_code(self):
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=self.icp(),
                             sources=[{'type': 'missing_provider'}])
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['error']['code'], 'UNKNOWN_PROVIDER')

    def test_invalid_provider_type_is_recorded_as_failed_task(self):
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=self.icp(),
                             sources=[{'type': ['directory']}])
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['error']['code'], 'INVALID_PROVIDER')

    def test_provider_failure_is_audited_with_provider_error_code(self):
        from providers.discovery_contract import DiscoveryProvider, register_provider

        class OfflineProvider(DiscoveryProvider):
            name = 'offline'
            source_type = 'search'

            def search(self, query, filters, limit):
                raise OSError('network unavailable')

        register_provider('offline_test', lambda source: OfflineProvider())
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=self.icp(),
                             sources=[{'type': 'offline_test'}])
        self.assertEqual(result['error']['code'], 'PROVIDER_FAILURE')
        self.assertEqual(self.db.execute("SELECT status FROM skill_runs ORDER BY rowid DESC LIMIT 1").fetchone()[0], 'failed')

    def test_provider_without_identity_is_rejected_before_search(self):
        from providers.discovery_contract import DiscoveryProvider, register_provider

        class NamelessProvider(DiscoveryProvider):
            def search(self, query, filters, limit):
                return []

        register_provider('nameless_test', lambda source: NamelessProvider())
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=self.icp(),
                             sources=[{'type': 'nameless_test'}])
        self.assertEqual(result['error']['code'], 'INVALID_PROVIDER')
