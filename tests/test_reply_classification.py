"""S4-11: each imported reply has a class and advances sales state."""

from unittest.mock import patch

from services import core
from tests.skill_scenario_fixture import SkillScenario


class ReplyClassificationTests(SkillScenario):
    def test_quote_reply_is_classified_and_updates_sales_state(self):
        company_id = self.company()
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (company_id,))
        person = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                     'source_url': 'https://example.org/team'})['data']
        self.invoke('04-outreach-followup', 'contact-verify',
                    id=person['contact_id'], reviewer='Human')
        draft = self.invoke('04-outreach-followup', 'draft', company_id=company_id,
            contact_id=person['contact_id'],
            draft={'subject': 'Industrial belt', 'body': 'Hello'})['data']
        self.invoke('04-outreach-followup', 'draft-approve',
                    id=draft['draft_id'], reviewer='Human')
        with patch.object(core, 'submit_smtp'):
            core.send(self.db, draft['draft_id'], 20)
        reply = self.invoke('04-outreach-followup', 'reply-import',
            company_id=company_id, message_id='quote-1',
            from_email='alex@example.org', subject='Quotation',
            body='Please send a quote', received_at='2026-12-01T09:00:00Z')['data']
        self.assertEqual(reply['category'], 'quote')
        state = self.invoke('04-outreach-followup', 'sales-state',
                            draft_id=draft['draft_id'])['data']
        self.assertEqual(state['status'], 'positive_reply')

    def test_all_core_reply_categories_have_explicit_classification(self):
        from services.replies import classify_reply
        cases = [('Interested', 'positive'), ('Not interested', 'negative'),
                 ('Please send a quote', 'quote'), ('Can we get a sample', 'sample'),
                 ('Please share technical specification', 'technical'),
                 ('Contact my colleague', 'referral'),
                 ('Unsubscribe', 'unsubscribe'), ('Hello there', 'unknown')]
        for message, expected in cases:
            with self.subTest(message=message):
                self.assertEqual(classify_reply('', message), expected)


if __name__ == '__main__':
    import unittest
    unittest.main()
