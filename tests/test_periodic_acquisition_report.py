"""S4-22: period boundaries constrain cohort, activity, and spending."""

from tests.skill_scenario_fixture import SkillScenario


class PeriodicAcquisitionReportTests(SkillScenario):
    def test_period_report_has_cohort_funnel_and_period_cost(self):
        icp_id = self.icp()
        new = self.invoke('02-prospect-discovery', 'discover', icp_id=icp_id,
            candidates=[{'name': 'Inside', 'website': 'https://inside.example.org',
                'source_url': 'https://inside.example.org'}])['data']['items'][0]['company_id']
        old = self.invoke('02-prospect-discovery', 'discover', icp_id=icp_id,
            candidates=[{'name': 'Outside', 'website': 'https://outside.example.org',
                'source_url': 'https://outside.example.org'}])['data']['items'][0]['company_id']
        self.db.execute("UPDATE companies SET created_at='2026-11-30T10:00:00Z' WHERE id=?", (old,))
        self.db.execute("UPDATE companies SET created_at='2026-12-01T10:00:00Z',status='qualified' WHERE id=?", (new,))
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (old,))
        self.db.execute('''INSERT INTO conversion_events(company_id,event,created_at)
            VALUES(?,?,?)''', (new, 'reply_positive', '2026-12-01T11:00:00Z'))
        for amount, date in ((2, '2026-12-01T12:00:00Z'),
                             (3, '2026-11-30T12:00:00Z')):
            self.db.execute('''INSERT INTO call_usage
                (provider,call_count,amount,currency,created_at) VALUES(?,?,?,?,?)''',
                ('bing_rss', 1, amount, 'USD', date))
        result = self.invoke('05-acquisition-intelligence', 'report-acquisition-period',
            start='2026-12-01', end='2026-12-02')
        self.assertEqual(result['status'], 'completed')
        data = result['data']
        self.assertEqual(data['cohort_funnel']['discovered'], 1)
        self.assertEqual(data['cohort_funnel']['qualified'], 1)
        self.assertEqual(data['cohort_funnel']['replied'], 1)
        self.assertEqual(data['conversion_rates']['discovered_to_qualified'], 1.0)
        self.assertEqual(data['conversion_rates']['replied_to_opportunity'], 0.0)
        self.assertEqual(data['cost']['known_usd'], 2)
        self.assertEqual(data['cost']['per_qualified_known_usd'], 2)
        self.assertEqual(data['period']['end_exclusive'], '2026-12-02T00:00:00Z')
        scoped = self.invoke('05-acquisition-intelligence', 'report-acquisition-period',
            start='2026-12-01', end='2026-12-02', icp_id=icp_id)['data']
        self.assertIsNone(scoped['cost']['per_qualified_known_usd'])

    def test_invalid_period_is_rejected(self):
        result = self.invoke('05-acquisition-intelligence', 'report-acquisition-period',
            start='2026-12-02', end='2026-12-01')
        self.assertEqual(result['status'], 'failed')


if __name__ == '__main__':
    import unittest
    unittest.main()
