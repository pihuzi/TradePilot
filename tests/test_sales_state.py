"""S4-01: sales status is shared by outreach and reporting Skills."""

from tests.skill_scenario_fixture import SkillScenario


class SalesStateTests(SkillScenario):
    def test_draft_and_approval_use_one_persisted_sales_state(self):
        company_id = self.company()
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (company_id,))
        contact = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer',
                     'email': 'alex@example.org', 'source_url': 'https://example.org/team'})['data']
        draft = self.invoke('04-outreach-followup', 'draft', company_id=company_id,
            contact_id=contact['contact_id'],
            draft={'subject': 'Industrial belts', 'body': 'Hello Alex'})['data']
        state = self.invoke('04-outreach-followup', 'sales-state',
                            draft_id=draft['draft_id'])['data']
        self.assertEqual(state['status'], 'pending_approval')
        report = self.invoke('03-prospect-research', 'research-report',
                             company_id=company_id)['data']
        self.assertEqual(report['sales'][0]['status'], 'pending_approval')
        self.invoke('04-outreach-followup', 'draft-approve',
                    id=draft['draft_id'], reviewer='Human')
        approved = self.invoke('04-outreach-followup', 'sales-state',
                               draft_id=draft['draft_id'])['data']
        self.assertEqual(approved['status'], 'approved')
        self.assertEqual([event['status'] for event in approved['history']],
                         ['draft', 'pending_approval', 'approved'])


if __name__ == '__main__':
    import unittest
    unittest.main()
