"""S3-15: a standard research report separates evidence, risk and unknowns."""

from tests.skill_scenario_fixture import SkillScenario


class ResearchReportTests(SkillScenario):
    def test_report_exposes_icp_profile_and_unknowns_without_inventing_match(self):
        company_id = self.company()
        result = self.invoke('03-prospect-research', 'research-report',
                             company_id=company_id)
        self.assertEqual(result['status'], 'completed')
        report = result['data']
        self.assertEqual(report['company']['name'], 'Example GmbH')
        self.assertEqual(report['icp']['product'], 'Industrial belt')
        self.assertEqual(report['profile']['products'], [])
        self.assertIsNone(report['qualification'])
        self.assertTrue(report['unknowns'])
        self.assertEqual(report['next_step'], '补充并人工核验业务证据')

    def test_report_lists_negative_evidence_with_source(self):
        company_id = self.company()
        negative = self.invoke('03-prospect-research', 'evidence-add',
            company_id=company_id, evidence={'claim': 'Does not make PU belts',
                'excerpt': 'We do not make PU belts',
                'source_url': 'https://example.org/products',
                'status': 'contradicted', 'evidence_category': 'product'})
        result = self.invoke('03-prospect-research', 'research-report',
                             company_id=company_id)
        risk = result['data']['risks'][0]
        self.assertEqual(risk['evidence_id'], negative['data']['evidence_id'])
        self.assertEqual(risk['source_url'], 'https://example.org/products')
        self.assertEqual(risk['verification_status'], 'unverified')


if __name__ == '__main__':
    import unittest
    unittest.main()
