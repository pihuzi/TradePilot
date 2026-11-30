from tests.skill_scenario_fixture import PROFILE, SkillScenario


class MarketICPScenarios(SkillScenario):
    def test_company_types_are_structured_for_discovery_strategy(self):
        profile = {**PROFILE, 'company_types': ['manufacturer', 'distributor']}
        result = self.invoke('01-market-icp', 'icp-create', profile=profile)
        self.assertEqual(result['data']['market_profile']['company_types'],
                         ['manufacturer', 'distributor'])

    def test_invalid_company_type_is_rejected(self):
        result = self.invoke('01-market-icp', 'icp-create',
                             profile={**PROFILE, 'company_types': ['manufacturer', '']})
        self.assertEqual(result['status'], 'failed')

    def test_structured_capabilities_and_criteria_are_published_with_approved_version(self):
        profile = {**PROFILE, 'product_capabilities': ['Wear resistant PU', 'Seamless weave'],
                   'icp_criteria': {'required': ['Makes conveying equipment'],
                                    'bonus': ['Exports to EU'], 'excluded': ['Retail only']}}
        created = self.invoke('01-market-icp', 'icp-create', profile=profile)
        self.assertEqual(created['data']['product_capabilities'], profile['product_capabilities'])
        self.assertEqual(created['data']['icp_criteria'], profile['icp_criteria'])
        identifier = created['data']['icp_id']
        self.assertEqual(self.invoke('01-market-icp', 'icp-approve',
                                     id=identifier, reviewer='Human')['data']['status'], 'approved')

    def test_invalid_criteria_cannot_create_draft(self):
        profile = {**PROFILE, 'icp_criteria': {'required': 'Makes equipment'}}
        self.assertEqual(self.invoke('01-market-icp', 'icp-create', profile=profile)['status'], 'failed')
        self.assertEqual(self.db.execute('SELECT count(*) FROM icp_profiles').fetchone()[0], 0)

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
