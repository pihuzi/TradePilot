from tests.skill_scenario_fixture import SkillScenario


class ResearchScenarios(SkillScenario):
    def test_normal_records_unverified_evidence(self):
        company_id = self.company()
        result = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Conveyors', 'excerpt': 'We make conveyors',
                      'source_url': 'https://example.org/products'})
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['data']['verification'], 'unverified')

    def test_exception_inference_cannot_be_verified_as_fact(self):
        company_id = self.company()
        evidence = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Likely buyer', 'excerpt': 'Possible purchasing role',
                      'source_url': 'https://example.org/about', 'status': 'inferred'})
        result = self.invoke('03-prospect-research', 'evidence-verify',
                             id=evidence['data']['evidence_id'], reviewer='Human')
        self.assertEqual(result['status'], 'failed')

    def test_boundary_discovery_only_is_not_qualified(self):
        result = self.invoke('03-prospect-research', 'assess', company_id=self.company())
        self.assertEqual(result['data']['decision'], 'researching')
