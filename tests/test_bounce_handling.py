"""S4-08: hard bounces suppress immediately; repeated soft bounces do too."""

from unittest.mock import patch

from services import core
from tests.skill_scenario_fixture import SkillScenario


class BounceHandlingTests(SkillScenario):
    def setUp(self):
        super().setUp()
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
        self.draft_id = draft['draft_id']

    def test_hard_bounce_is_idempotent_and_suppresses_address(self):
        payload = {'draft_id': self.draft_id, 'event_id': 'bounce-hard-1',
                   'kind': 'hard', 'provider': 'mail_export',
                   'occurred_at': '2026-12-01T09:00:00Z'}
        first = self.invoke('04-outreach-followup', 'bounce-record', **payload)['data']
        second = self.invoke('04-outreach-followup', 'bounce-record', **payload)['data']
        self.assertEqual(first['bounce_id'], second['bounce_id'])
        self.assertTrue(second['duplicate'])
        self.assertTrue(first['suppressed'])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM suppression_entries WHERE scope='email' AND key='alex@example.org'").fetchone()[0], 1)

    def test_three_soft_bounces_suppress_address(self):
        statuses = []
        for number in range(3):
            result = self.invoke('04-outreach-followup', 'bounce-record',
                draft_id=self.draft_id, event_id=f'bounce-soft-{number}',
                kind='soft', provider='mail_export',
                occurred_at=f'2026-12-01T09:0{number}:00Z')['data']
            statuses.append(result['suppressed'])
        self.assertEqual(statuses, [False, False, True])

    def test_bounce_uses_recipient_snapshot_if_contact_email_changes(self):
        self.db.execute('''UPDATE contacts SET email='new@example.org'
            WHERE id=(SELECT contact_id FROM outreach_drafts WHERE id=?)''',
            (self.draft_id,))
        result = self.invoke('04-outreach-followup', 'bounce-record',
            draft_id=self.draft_id, event_id='bounce-old-address', kind='hard',
            provider='mail_export', occurred_at='2026-12-01T09:00:00Z')['data']
        self.assertTrue(result['suppressed'])
        address = self.db.execute('SELECT recipient_email FROM bounce_records WHERE id=?',
                                  (result['bounce_id'],)).fetchone()[0]
        self.assertEqual(address, 'alex@example.org')


if __name__ == '__main__':
    import unittest
    unittest.main()
