"""A fixed 20-company baseline reports unknown external model usage honestly."""

from tests.skill_scenario_fixture import SkillScenario


class TokenBaselineTests(SkillScenario):
    def test_twenty_company_cohort_has_explicit_unknown_model_metrics(self):
        from services.token_baseline import baseline_report
        icp_id = self.icp()
        for index in range(20):
            self.invoke('02-prospect-discovery', 'candidate-add', icp_id=icp_id,
                candidate={'name': f'Candidate {index}',
                           'source_url': f'https://company-{index}.example.org'})
        report = baseline_report(self.db, icp_id)
        self.assertEqual(report['cohort_size'], 20)
        self.assertEqual(report['tradepilot_model_usage']['calls'], 0)
        self.assertIsNone(report['studio_agent_usage'])
        self.assertIsNone(report['total_model_cost'])
        self.assertEqual(report['quality']['qualified'], 0)


if __name__ == '__main__':
    import unittest
    unittest.main()
