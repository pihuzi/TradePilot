"""S3-20: qualification recommendation explains its decision."""

import json
from pathlib import Path

from tests.skill_scenario_fixture import SkillScenario


class QualificationDecisionTests(SkillScenario):
    def test_unknown_critical_condition_is_pending_and_explained(self):
        company_id = self.company()
        result = self.invoke('03-prospect-research', 'assess', company_id=company_id)['data']
        recommendation = result['qualification_recommendation']
        self.assertEqual(recommendation['status'], 'pending_verification')
        self.assertTrue(recommendation['reasons'])

    def test_reviewed_negative_is_unqualified_with_evidence_id(self):
        company_id = self.company()
        negative = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'No longer makes belts', 'excerpt': 'Production ended',
                'source_url': 'https://example.org/notice', 'status': 'contradicted',
                'related_icp_criteria': [{'key': 'product', 'value': 'Industrial belt'}]})['data']
        self.invoke('03-prospect-research', 'evidence-review-negative',
                    id=negative['evidence_id'], reviewer='Human')
        result = self.invoke('03-prospect-research', 'assess', company_id=company_id)['data']
        self.assertEqual(result['qualification_recommendation']['status'], 'unqualified')
        self.assertIn(negative['evidence_id'],
                      result['qualification_recommendation']['evidence_ids'])

    def test_configured_thresholds_can_recommend_qualified(self):
        company_id = self.company()
        positive = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Makes Industrial belt', 'excerpt': 'Industrial belt range',
                'source_url': 'https://example.org/products',
                'related_icp_criteria': [{'key': 'product', 'value': 'Industrial belt'}]})['data']
        self.invoke('03-prospect-research', 'evidence-verify',
                    id=positive['evidence_id'], reviewer='Human')
        rules_path = Path(self.temp.name) / 'rules.json'
        rules_path.write_text(json.dumps({'version': 'test-qualification', 'weights': {
            'product_business_match': 90, 'company_type_match': 0,
            'application_match': 0, 'demand_signal': 0, 'procurement_role': 0},
            'min_match_score': 80, 'min_evidence_confidence': 50,
            'required_dimensions': ['product_business_match']}), encoding='utf-8')
        result = self.invoke('03-prospect-research', 'assess',
            company_id=company_id, rules_path=str(rules_path))['data']
        self.assertEqual(result['qualification_recommendation']['status'], 'qualified')
        self.assertEqual(result['qualification_recommendation']['reasons'],
                         ['匹配度、证据置信度和必要条件均达到规则要求；仍需人工确认资格'])


if __name__ == '__main__':
    import unittest
    unittest.main()
