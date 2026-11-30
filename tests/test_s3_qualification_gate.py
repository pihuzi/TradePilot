"""S3 acceptance: reviewed fit and confidence control the approval gate."""

import json
from pathlib import Path

from tests.skill_scenario_fixture import SkillScenario


class S3QualificationGateTests(SkillScenario):
    def test_default_rule_requires_product_match_even_when_other_dimensions_score_high(self):
        company_id = self.company()
        evidence = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Manufacturer and conveying application',
                'excerpt': 'We manufacture conveying machinery for buyers',
                'source_url': 'https://example.org/about',
                'evidence_category': 'procurement',
                'related_icp_criteria': [
                    {'key': 'company_types', 'value': 'manufacturer'},
                    {'key': 'application', 'value': 'Conveying'},
                    {'key': 'roles', 'value': 'Buyer'}]})['data']
        self.invoke('03-prospect-research', 'evidence-verify',
                    id=evidence['evidence_id'], reviewer='Human')
        result = self.invoke('03-prospect-research', 'assess', company_id=company_id)['data']
        self.assertGreaterEqual(result['icp_match_score'], 60)
        self.assertEqual(result['rule_evaluation']['required_unknown'],
                         ['product_business_match'])
        self.assertEqual(result['decision'], 'researching')

    def test_legacy_high_score_without_icp_evidence_cannot_be_approved(self):
        company_id = self.company()
        evidence = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'General business text', 'excerpt': 'General business text',
                'source_url': 'https://example.org/about'})['data']
        self.invoke('03-prospect-research', 'evidence-verify',
                    id=evidence['evidence_id'], reviewer='Human')
        result = self.invoke('03-prospect-research', 'assess', company_id=company_id)['data']
        self.assertEqual(result['qualification_recommendation']['status'],
                         'pending_verification')
        self.assertEqual(result['score'], result['icp_match_score'])
        self.assertEqual(result['decision'], 'researching')
        with self.assertRaises(ValueError):
            from services.core import qualify
            qualify(self.db, company_id, 'Human', 'qualified')

    def test_reviewed_company_type_can_satisfy_required_rule(self):
        company_id = self.company()
        evidence = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Manufacturer', 'excerpt': 'We manufacture belts',
                'source_url': 'https://example.org/about',
                'related_icp_criteria': [{'key': 'company_types',
                                          'value': 'manufacturer'}]})['data']
        self.invoke('03-prospect-research', 'evidence-verify',
                    id=evidence['evidence_id'], reviewer='Human')
        rules_path = Path(self.temp.name) / 'rules.json'
        rules_path.write_text(json.dumps({'version': 'type-gate', 'weights': {
            'product_business_match': 0, 'company_type_match': 100,
            'application_match': 0, 'demand_signal': 0, 'procurement_role': 0},
            'min_match_score': 80, 'min_evidence_confidence': 50,
            'required_dimensions': ['company_type_match']}), encoding='utf-8')
        result = self.invoke('03-prospect-research', 'assess',
            company_id=company_id, rules_path=str(rules_path))['data']
        self.assertEqual(result['icp_match_score'], 100)
        self.assertEqual(result['decision'], 'pending_review')
        approved = self.invoke('03-prospect-research', 'qualify',
            company_id=company_id, reviewer='Human', decision='qualified',
            rules_path=str(rules_path))['data']
        self.assertEqual(approved['status'], 'qualified')
        reassessed = self.invoke('03-prospect-research', 'assess',
            company_id=company_id, rules_path=str(rules_path))['data']
        self.assertEqual(reassessed['decision'], 'qualified')

    def test_reassessment_does_not_erase_human_rejection(self):
        company_id = self.company()
        evidence = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Manufactures industrial belts for conveying',
                'excerpt': 'We manufacture industrial belts for conveying',
                'source_url': 'https://example.org/products',
                'related_icp_criteria': [
                    {'key': 'product', 'value': 'Industrial belt'},
                    {'key': 'application', 'value': 'Conveying'},
                    {'key': 'company_types', 'value': 'manufacturer'}]})['data']
        self.invoke('03-prospect-research', 'evidence-verify',
                    id=evidence['evidence_id'], reviewer='Human')
        self.invoke('03-prospect-research', 'assess', company_id=company_id)
        self.invoke('03-prospect-research', 'qualify', company_id=company_id,
                    reviewer='Human', decision='rejected')
        reassessed = self.invoke('03-prospect-research', 'assess',
                                 company_id=company_id)['data']
        self.assertEqual(reassessed['decision'], 'rejected')
        report = self.invoke('03-prospect-research', 'research-report',
                             company_id=company_id)['data']
        self.assertIn('人工拒绝', report['next_step'])

    def test_new_negative_evidence_blocks_approval_after_assessment(self):
        company_id = self.company()
        positive = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Manufactures industrial belts for conveying',
                'excerpt': 'We manufacture industrial belts for conveying',
                'source_url': 'https://example.org/products',
                'related_icp_criteria': [
                    {'key': 'product', 'value': 'Industrial belt'},
                    {'key': 'application', 'value': 'Conveying'},
                    {'key': 'company_types', 'value': 'manufacturer'}]})['data']
        self.invoke('03-prospect-research', 'evidence-verify',
                    id=positive['evidence_id'], reviewer='Human')
        self.assertEqual(self.invoke('03-prospect-research', 'assess',
                         company_id=company_id)['data']['decision'], 'pending_review')
        negative = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'No longer manufactures belts',
                'excerpt': 'Belt production ended',
                'source_url': 'https://example.org/notice', 'status': 'contradicted',
                'related_icp_criteria': [{'key': 'product',
                                          'value': 'Industrial belt'}]})['data']
        self.invoke('03-prospect-research', 'evidence-review-negative',
                    id=negative['evidence_id'], reviewer='Human')
        blocked = self.invoke('03-prospect-research', 'qualify',
            company_id=company_id, reviewer='Human', decision='qualified')
        self.assertEqual(blocked['status'], 'failed')


if __name__ == '__main__':
    import unittest
    unittest.main()
