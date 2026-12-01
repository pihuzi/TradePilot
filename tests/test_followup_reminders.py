"""S4-14: scheduled follow-up tasks can be queried when overdue."""

from tests.skill_scenario_fixture import SkillScenario


class FollowupReminderTests(SkillScenario):
    def test_schedule_reason_and_due_query(self):
        company_id = self.company()
        self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                     'source_url': 'https://example.org/team'})
        self.invoke('04-outreach-followup', 'reply-import', company_id=company_id,
            message_id='reminder-1', from_email='alex@example.org',
            subject='Quote request', body='Please send a quote',
            received_at='2026-12-01T09:00:00Z')
        task = self.invoke('04-outreach-followup', 'followup-list',
                           company_id=company_id)['data']['items'][0]
        scheduled = self.invoke('04-outreach-followup', 'followup-schedule',
            task_id=task['id'], due_at='2026-12-03T10:00:00Z',
            reason='报价资料需人工确认')['data']
        self.assertEqual(scheduled['due_at'], '2026-12-03T10:00:00Z')
        self.assertEqual(scheduled['due_reason'], '报价资料需人工确认')
        before = self.invoke('04-outreach-followup', 'followup-due',
            as_of='2026-12-03T09:59:00Z')['data']['items']
        overdue = self.invoke('04-outreach-followup', 'followup-due',
            as_of='2026-12-03T10:01:00Z')['data']['items']
        self.assertEqual(before, [])
        self.assertEqual([item['id'] for item in overdue], [task['id']])


if __name__ == '__main__':
    import unittest
    unittest.main()
