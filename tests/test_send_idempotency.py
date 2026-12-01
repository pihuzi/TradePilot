"""S4-04: one draft owns one durable send task and one transport attempt."""

from unittest.mock import patch

from services import core
from tests.skill_scenario_fixture import SkillScenario


class SendIdempotencyTests(SkillScenario):
    def setUp(self):
        super().setUp()
        company_id = self.company()
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (company_id,))
        person = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                     'source_url': 'https://example.org/team'})['data']
        self.invoke('04-outreach-followup', 'contact-verify',
                    id=person['contact_id'], reviewer='Human')
        self.draft_id = self.invoke('04-outreach-followup', 'draft',
            company_id=company_id, contact_id=person['contact_id'],
            draft={'subject': 'Industrial belt', 'body': 'Hello Alex'})['data']['draft_id']

    def test_same_or_new_key_does_not_send_draft_twice(self):
        self.invoke('04-outreach-followup', 'draft-approve',
                    id=self.draft_id, reviewer='Human')
        with patch.object(core, 'submit_smtp') as transport:
            first = core.send(self.db, self.draft_id, 20, idempotency_key='campaign-1')
            repeat = core.send(self.db, self.draft_id, 20, idempotency_key='campaign-1')
            self.assertEqual(first['send_task_id'], repeat['send_task_id'])
            self.assertTrue(repeat['duplicate'])
            transport.assert_called_once()
            with self.assertRaisesRegex(ValueError, '幂等键'):
                core.send(self.db, self.draft_id, 20, idempotency_key='campaign-2')

    def test_transport_exception_never_automatically_retries(self):
        self.invoke('04-outreach-followup', 'draft-approve',
                    id=self.draft_id, reviewer='Human')
        with patch.object(core, 'submit_smtp', side_effect=OSError('connection lost')) as transport:
            with self.assertRaises(OSError):
                core.send(self.db, self.draft_id, 20, idempotency_key='campaign-3')
            result = core.send(self.db, self.draft_id, 20, idempotency_key='campaign-3')
            self.assertEqual(result['status'], 'uncertain')
            self.assertTrue(result['duplicate'])
            transport.assert_called_once()


if __name__ == '__main__':
    import unittest
    unittest.main()
