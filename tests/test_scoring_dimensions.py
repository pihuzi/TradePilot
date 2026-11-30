"""S3-16: fit and evidence confidence describe different questions."""

from tests.skill_scenario_fixture import SkillScenario


class ScoringDimensionsTests(SkillScenario):
    def test_verified_product_evidence_changes_fit_and_confidence_independently(self):
        company_id = self.company()
        initial = self.invoke('03-prospect-research', 'assess', company_id=company_id)['data']
        self.assertEqual(initial['icp_match_score'], 0)
        self.assertEqual(initial['evidence_confidence'], 0)
        first = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Makes Industrial belt', 'excerpt': 'Industrial belt',
                'source_url': 'https://example.org/products',
                'related_icp_criteria': [{'key': 'product', 'value': 'Industrial belt'}]})['data']
        before_verify = self.invoke('03-prospect-research', 'assess',
                                    company_id=company_id)['data']
        self.assertEqual(before_verify['icp_match_score'], 0)
        self.invoke('03-prospect-research', 'evidence-verify',
                    id=first['evidence_id'], reviewer='Human')
        scored = self.invoke('03-prospect-research', 'assess', company_id=company_id)['data']
        self.assertGreater(scored['icp_match_score'], 0)
        self.assertGreater(scored['evidence_confidence'], 0)
        self.assertEqual(scored['dimensions']['product_business_match']['evidence_ids'],
                         [first['evidence_id']])
        report = self.invoke('03-prospect-research', 'research-report',
                             company_id=company_id)['data']
        self.assertEqual(report['scoring']['icp_match_score'], scored['icp_match_score'])
        self.assertEqual(report['scoring']['evidence_confidence'], scored['evidence_confidence'])


if __name__ == '__main__':
    import unittest
    unittest.main()
