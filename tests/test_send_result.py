"""S4-09: SMTP acceptance, delivery confirmation and bounce are distinct."""

from unittest.mock import patch

from services import core
from tests.skill_scenario_fixture import SkillScenario


class SendResultTests(SkillScenario):
    def test_smtp_submission_is_not_delivery_and_bounce_is_reported(self):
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
        result = self.invoke('04-outreach-followup', 'send-result',
                             send_task_id=sent['send_task_id'])['data']
        self.assertEqual(result['submission_status'], 'submitted')
        self.assertEqual(result['delivery_status'], 'unknown')
        self.invoke('04-outreach-followup', 'bounce-record',
            draft_id=draft['draft_id'], event_id='hard-1', kind='hard',
            provider='mail_export', occurred_at='2026-12-01T09:00:00Z')
        bounced = self.invoke('04-outreach-followup', 'send-result',
                              send_task_id=sent['send_task_id'])['data']
        self.assertEqual(bounced['delivery_status'], 'bounced')
        self.assertEqual(bounced['bounce_kind'], 'hard')
        self.invoke('04-outreach-followup', 'bounce-record',
            draft_id=draft['draft_id'], event_id='soft-later', kind='soft',
            provider='mail_export', occurred_at='2026-12-01T09:05:00Z')
        still_bounced = self.invoke('04-outreach-followup', 'send-result',
                                    send_task_id=sent['send_task_id'])['data']
        self.assertEqual(still_bounced['delivery_status'], 'bounced')


if __name__ == '__main__':
    import unittest
    unittest.main()
