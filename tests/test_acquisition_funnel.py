"""S4-17: every adjacent funnel stage and conversion rate is visible."""

from tests.skill_scenario_fixture import SkillScenario


class AcquisitionFunnelTests(SkillScenario):
    def test_report_includes_all_adjacent_stage_rates(self):
        company_id = self.company()
        report = self.invoke('05-acquisition-intelligence', 'report-acquisition')['data']
        self.assertEqual(report['funnel']['discovered'], 1)
        self.assertEqual(report['funnel']['researched'], 0)
        self.assertEqual(report['conversion_rates']['discovered_to_researched'], 0.0)
        self.assertEqual(report['conversion_rates']['researched_to_qualified'], None)
        self.assertEqual(report['conversion_rates']['qualified_to_contacted'], None)
        self.assertEqual(report['conversion_rates']['contacted_to_replied'], None)
        self.assertEqual(report['conversion_rates']['replied_to_opportunity'], None)

        item = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Product', 'excerpt': 'Industrial belt catalog',
                'source_url': 'https://example.org/products'})['data']
        self.invoke('03-prospect-research', 'evidence-verify',
                    id=item['evidence_id'], reviewer='Human')
        after = self.invoke('05-acquisition-intelligence', 'report-acquisition')['data']
        self.assertEqual(after['funnel']['researched'], 1)
        self.assertEqual(after['conversion_rates']['discovered_to_researched'], 1.0)
        self.assertEqual(after['conversion_rates']['researched_to_qualified'], 0.0)


if __name__ == '__main__':
    import unittest
    unittest.main()
