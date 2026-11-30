from tests.skill_scenario_fixture import SkillScenario


class DiscoveryScenarios(SkillScenario):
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
