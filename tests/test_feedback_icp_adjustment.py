"""S4-20: observed outcomes drive review, while ICP changes keep version approval."""

from tests.skill_scenario_fixture import SkillScenario, PROFILE
from tests.test_icp_effectiveness import create_sent_companies


class FeedbackICPAdjustmentTests(SkillScenario):
    def test_feedback_names_better_version_and_preserves_manual_approval(self):
        first = self.icp()
        second = self.invoke('01-market-icp', 'icp-create', profile=PROFILE)['data']['icp_id']
        self.invoke('01-market-icp', 'icp-approve', id=second, reviewer='Human')
        create_sent_companies(self, first, 5, positive=1)
        create_sent_companies(self, second, 5, positive=3)
        report = self.invoke('05-acquisition-intelligence', 'report-acquisition')['data']
        suggestions = {row['icp_id']: row for row in report['icp_suggestions']}
        self.assertEqual(suggestions[first]['recommended_action'], 'review_against_leader')
        self.assertEqual(suggestions[first]['comparison_icp_id'], second)
        self.assertEqual(suggestions[first]['basis']['positive_reply_rate'], 0.2)
        self.assertEqual(suggestions[second]['recommended_action'], 'retain_version')
        self.assertTrue(suggestions[first]['approval_required'])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM icp_profiles').fetchone()[0], 2)

        revised = {**PROFILE, 'industries': ['Packaging']}
        created = self.invoke('01-market-icp', 'icp-create', profile=revised)['data']
        self.assertEqual(created['version'], 3)
        self.assertEqual(created['status'], 'draft')
        self.assertEqual(self.invoke('02-prospect-discovery', 'discover',
            icp_id=created['icp_id'], candidates=[{'name': 'New Lead',
                'website': 'https://new.example.org',
                'source_url': 'https://new.example.org'}])['status'], 'failed')
        self.invoke('01-market-icp', 'icp-approve', id=created['icp_id'], reviewer='Human')
        self.assertEqual(self.db.execute('SELECT status FROM icp_profiles WHERE id=?',
                                        (created['icp_id'],)).fetchone()[0], 'approved')
        self.assertEqual(self.db.execute('SELECT status FROM icp_profiles WHERE id=?',
                                        (first,)).fetchone()[0], 'approved')


if __name__ == '__main__':
    import unittest
    unittest.main()
