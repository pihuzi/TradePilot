"""S4-12: reply category traces to raw mail and outbound activity."""

from unittest.mock import patch

from services import core
from tests.skill_scenario_fixture import SkillScenario


class ReplyEvidenceTests(SkillScenario):
    def test_reply_keeps_raw_mail_and_explicit_send_task_link(self):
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
            sent = core.send(self.db, draft['draft_id'], 20)
        raw = 'From: alex@example.org\nSubject: Quote request\n\nPlease send price details'
        imported = self.invoke('04-outreach-followup', 'reply-import',
            company_id=company_id, message_id='reply-evidence-1',
            from_email='alex@example.org', subject='Quote request',
            body='Please send price details', received_at='2026-12-01T09:00:00Z',
            raw_message=raw, send_task_id=sent['send_task_id'])['data']
        evidence = self.invoke('04-outreach-followup', 'reply-evidence',
                               reply_id=imported['reply_id'])['data']
        self.assertEqual(evidence['raw_message'], raw)
        self.assertEqual(evidence['received_at'], '2026-12-01T09:00:00Z')
        self.assertEqual(evidence['category'], 'quote')
        self.assertEqual(evidence['send_task_id'], sent['send_task_id'])
        self.assertEqual(evidence['association_method'], 'explicit')
        self.assertTrue(evidence['outbound_activities'])


if __name__ == '__main__':
    import unittest
    unittest.main()
