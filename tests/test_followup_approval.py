"""S4-15: important reply actions need recorded human confirmation."""

from tests.skill_scenario_fixture import SkillScenario


class FollowupApprovalTests(SkillScenario):
    def test_quote_task_cannot_complete_before_human_confirmation(self):
        company_id = self.company()
        self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                     'source_url': 'https://example.org/team'})
        self.invoke('04-outreach-followup', 'reply-import', company_id=company_id,
            message_id='approval-quote-1', from_email='alex@example.org',
            subject='Quote request', body='Please send a quote',
            received_at='2026-12-01T09:00:00Z')
        task = self.invoke('04-outreach-followup', 'followup-list',
                           company_id=company_id)['data']['items'][0]
        blocked = self.invoke('04-outreach-followup', 'followup-complete',
            task_id=task['id'], reviewer='Human')
        self.assertEqual(blocked['status'], 'failed')
        approved = self.invoke('04-outreach-followup', 'followup-confirm',
            task_id=task['id'], reviewer='Human', decision='approved',
            note='报价内容由销售人员单独审核')['data']
        self.assertEqual(approved['approval_status'], 'approved')
        done = self.invoke('04-outreach-followup', 'followup-complete',
            task_id=task['id'], reviewer='Human')['data']
        self.assertEqual(done['status'], 'completed')


if __name__ == '__main__':
    import unittest
    unittest.main()
