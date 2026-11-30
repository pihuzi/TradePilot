"""S3-18: reviewed contradictory evidence must affect the conclusion."""

from tests.skill_scenario_fixture import SkillScenario


class NegativeScoringTests(SkillScenario):
    def test_reviewed_product_contradiction_cancels_positive_fit(self):
        company_id = self.company()
        positive = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Makes Industrial belt', 'excerpt': 'Industrial belts',
                'source_url': 'https://example.org/products',
                'related_icp_criteria': [{'key': 'product', 'value': 'Industrial belt'}]})['data']
        self.invoke('03-prospect-research', 'evidence-verify',
                    id=positive['evidence_id'], reviewer='Human')
        before = self.invoke('03-prospect-research', 'assess', company_id=company_id)['data']
        self.assertGreater(before['icp_match_score'], 0)
        negative = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Does not make Industrial belt',
                'excerpt': 'We no longer manufacture industrial belts',
                'source_url': 'https://example.org/notice', 'status': 'contradicted',
                'related_icp_criteria': [{'key': 'product', 'value': 'Industrial belt'}]})['data']
        reviewed = self.invoke('03-prospect-research', 'evidence-review-negative',
                               id=negative['evidence_id'], reviewer='Human')['data']
        self.assertEqual(reviewed['verification_status'], 'verified')
        after = self.invoke('03-prospect-research', 'assess', company_id=company_id)['data']
        self.assertEqual(after['icp_match_score'], 0)
        self.assertEqual(after['dimensions']['product_business_match']['status'], 'contradicted')
        self.assertEqual(after['decision'], 'researching')
        self.assertIn(negative['evidence_id'], after['negative_evidence_ids'])


if __name__ == '__main__':
    import unittest
    unittest.main()
