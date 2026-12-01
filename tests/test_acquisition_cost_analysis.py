"""S4-21: known spending by channel and honest unit cost."""

from tests.skill_scenario_fixture import SkillScenario


class AcquisitionCostAnalysisTests(SkillScenario):
    def test_four_channels_and_unknown_prices_are_separate(self):
        icp_id = self.icp()
        company_id = self.invoke('02-prospect-discovery', 'discover', icp_id=icp_id,
            candidates=[{'name': 'Cost Example', 'website': 'https://cost.example.org',
                'source_url': 'https://cost.example.org'}])['data']['items'][0]['company_id']
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (company_id,))
        for provider, model, amount, currency in (
            ('bing_rss', None, 2, 'USD'), ('apollo', None, 3, 'USD'),
            ('openai', 'gpt-example', 4, 'USD'), ('smtp', None, 1, 'USD'),
            ('smtp', None, None, 'USD'), ('regional_api', None, 5, 'EUR')):
            self.db.execute('''INSERT INTO call_usage
                (provider,model,call_count,amount,currency,created_at)
                VALUES(?,?,?,?,?,?)''',
                (provider, model, 1, amount, currency, '2026-12-01T00:00:00Z'))
        result = self.invoke('05-acquisition-intelligence', 'report-acquisition')['data']['cost']
        self.assertEqual(result['by_category']['search']['known_usd'], 2)
        self.assertEqual(result['by_category']['data']['known_usd'], 3)
        self.assertEqual(result['by_category']['model']['known_usd'], 4)
        self.assertEqual(result['by_category']['email']['known_usd'], 1)
        self.assertEqual(result['by_category']['email']['unknown_cost_calls'], 1)
        self.assertEqual(result['by_category']['unclassified']['known_other_currencies'], {'EUR': 5})
        self.assertEqual(result['per_qualified_known_usd'], 10)
        self.assertEqual(result['per_qualified'], 10)
        self.assertFalse(result['total_cost_complete'])
        self.assertEqual(result['effective_customer_definition'], 'qualified_company')


if __name__ == '__main__':
    import unittest
    unittest.main()
