"""S3-16: fit and evidence confidence describe different questions."""

import json
from pathlib import Path

from services.scoring import load_rules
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

    def test_rule_file_changes_weights_and_reports_thresholds_and_required_gaps(self):
        company_id = self.company()
        added = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Makes Industrial belt', 'excerpt': 'Industrial belt range',
                'source_url': 'https://example.org/products',
                'related_icp_criteria': [{'key': 'product', 'value': 'Industrial belt'}]})['data']
        self.invoke('03-prospect-research', 'evidence-verify',
                    id=added['evidence_id'], reviewer='Human')
        rules_path = Path(self.temp.name) / 'rules.json'
        rules_path.write_text(json.dumps({'version': 'custom-1', 'weights': {
            'product_business_match': 90, 'company_type_match': 0,
            'application_match': 0, 'demand_signal': 0, 'procurement_role': 0},
            'min_match_score': 95, 'min_evidence_confidence': 80,
            'required_dimensions': ['company_type_match']}), encoding='utf-8')
        result = self.invoke('03-prospect-research', 'assess',
            company_id=company_id, rules_path=str(rules_path))['data']
        self.assertEqual(result['icp_match_score'], 100)
        self.assertEqual(result['evidence_confidence'], 50)
        self.assertEqual(result['rule_evaluation']['version'], 'custom-1')
        self.assertFalse(result['rule_evaluation']['confidence_threshold_met'])
        self.assertEqual(result['rule_evaluation']['required_unknown'],
                         ['company_type_match'])

    def test_invalid_required_dimension_is_rejected_as_rule_error(self):
        rules_path = Path(self.temp.name) / 'invalid-rules.json'
        rules_path.write_text(json.dumps({'version': 'custom-2', 'weights': {
            'product_business_match': 25, 'company_type_match': 20,
            'application_match': 20, 'demand_signal': 15, 'procurement_role': 10},
            'min_match_score': 60, 'min_evidence_confidence': 50,
            'required_dimensions': [{}]}), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'required_dimensions'):
            load_rules(rules_path)


if __name__ == '__main__':
    import unittest
    unittest.main()
