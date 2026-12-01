"""S4-03: approval belongs to the exact message reviewed by a human."""

from unittest.mock import patch

from services import core
from tests.skill_scenario_fixture import SkillScenario


class OutreachApprovalSnapshotTests(SkillScenario):
    def setUp(self):
        super().setUp()
        self.company_id = self.company()
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (self.company_id,))
        person = self.invoke('04-outreach-followup', 'contact-add',
            company_id=self.company_id, contact={'name': 'Alex', 'job_title': 'Buyer',
                'email': 'alex@example.org', 'source_url': 'https://example.org/team'})['data']
        self.contact_id = person['contact_id']
        self.invoke('04-outreach-followup', 'contact-verify',
                    id=self.contact_id, reviewer='Human')
        self.draft_id = self.invoke('04-outreach-followup', 'draft',
            company_id=self.company_id, contact_id=self.contact_id,
            draft={'subject': 'Industrial belt', 'body': 'Hello Alex'})['data']['draft_id']

    def test_unapproved_message_never_reaches_transport(self):
        with patch.object(core, 'submit_smtp') as transport:
            with self.assertRaises(ValueError):
                core.send(self.db, self.draft_id, 20)
            transport.assert_not_called()

    def test_approval_snapshot_rejects_changed_message(self):
        approved = self.invoke('04-outreach-followup', 'draft-approve',
                               id=self.draft_id, reviewer='Human')['data']
        self.assertTrue(approved['approval_hash'])
        self.db.execute('UPDATE outreach_drafts SET body=? WHERE id=?',
                        ('Changed after approval', self.draft_id))
        with patch.object(core, 'submit_smtp') as transport:
            with self.assertRaisesRegex(ValueError, '重新审批'):
                core.send(self.db, self.draft_id, 20)
            transport.assert_not_called()
        renewed = self.invoke('04-outreach-followup', 'draft-approve',
                              id=self.draft_id, reviewer='Human')['data']
        self.assertNotEqual(renewed['approval_hash'], approved['approval_hash'])
        with patch.object(core, 'submit_smtp') as transport:
            sent = core.send(self.db, self.draft_id, 20)
            self.assertEqual(sent['status'], 'submitted')
            transport.assert_called_once()


if __name__ == '__main__':
    import unittest
    unittest.main()
