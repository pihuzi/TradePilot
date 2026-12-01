"""S4-16: explicit opportunity links back to a real reply."""

from tests.skill_scenario_fixture import SkillScenario


class OpportunityTests(SkillScenario):
    def test_human_creates_and_advances_opportunity_from_reply(self):
        company_id = self.company()
        self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                     'source_url': 'https://example.org/team'})
        reply = self.invoke('04-outreach-followup', 'reply-import', company_id=company_id,
            message_id='opportunity-1', from_email='alex@example.org',
            subject='Quote request', body='Please send a quote',
            received_at='2026-12-01T09:00:00Z')['data']
        created = self.invoke('04-outreach-followup', 'opportunity-create',
            company_id=company_id, reply_id=reply['reply_id'],
            owner='Human', title='Industrial belt project')['data']
        self.assertEqual(created['stage'], 'new')
        advanced = self.invoke('04-outreach-followup', 'opportunity-update',
            opportunity_id=created['opportunity_id'], stage='discovery',
            reviewer='Human', note='Initial call scheduled')['data']
        self.assertEqual(advanced['stage'], 'discovery')
        listing = self.invoke('04-outreach-followup', 'opportunity-list',
                              company_id=company_id)['data']['items']
        self.assertEqual(listing[0]['reply_id'], reply['reply_id'])
        self.assertEqual(listing[0]['stage'], 'discovery')
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM conversion_events WHERE event='opportunity'").fetchone()[0], 1)


if __name__ == '__main__':
    import unittest
    unittest.main()
