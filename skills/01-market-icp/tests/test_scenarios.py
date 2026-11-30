from tests.skill_scenario_fixture import PROFILE, SkillScenario


class MarketICPScenarios(SkillScenario):
    def test_normal_creates_draft(self):
        result = self.invoke('01-market-icp', 'icp-create', profile=PROFILE)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['data']['status'], 'draft')

    def test_exception_rejects_missing_product(self):
        result = self.invoke('01-market-icp', 'icp-create',
                             profile={key: value for key, value in PROFILE.items() if key != 'product'})
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(self.db.execute('SELECT count(*) FROM icp_profiles').fetchone()[0], 0)

    def test_boundary_cannot_approve_twice(self):
        identifier = self.icp()
        result = self.invoke('01-market-icp', 'icp-approve', id=identifier, reviewer='Human')
        self.assertEqual(result['status'], 'failed')
