"""S4-13: reply categories create structured human work items."""

from tests.skill_scenario_fixture import SkillScenario


class FollowupTaskTests(SkillScenario):
    def test_quote_and_sample_replies_create_traceable_tasks(self):
        company_id = self.company()
        self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                     'source_url': 'https://example.org/team'})
        for index, (subject, body) in enumerate((('Quote request', 'Send a quote'),
                                                  ('Sample request', 'Need a sample'))):
            self.invoke('04-outreach-followup', 'reply-import', company_id=company_id,
                message_id=f'followup-{index}', from_email='alex@example.org',
                subject=subject, body=body, received_at='2026-12-01T09:00:00Z')
        result = self.invoke('04-outreach-followup', 'followup-list',
                             company_id=company_id)['data']['items']
        self.assertEqual([item['action_type'] for item in result], ['quote', 'sample'])
        self.assertTrue(all(item['reply_id'] for item in result))
        self.assertTrue(all(item['status'] == 'pending' for item in result))


if __name__ == '__main__':
    import unittest
    unittest.main()
