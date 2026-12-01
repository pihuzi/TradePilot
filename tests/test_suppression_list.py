"""S4-07: unsubscribe persists beyond one contact record."""

from tests.skill_scenario_fixture import SkillScenario


class SuppressionListTests(SkillScenario):
    def test_unsubscribe_blocks_new_contact_at_same_company(self):
        company_id = self.company()
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (company_id,))
        person = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                     'source_url': 'https://example.org/team'})['data']
        result = self.invoke('04-outreach-followup', 'reply-import',
            company_id=company_id, message_id='stop-1', from_email='alex@example.org',
            subject='Unsubscribe', body='Please remove me',
            received_at='2026-12-01T09:00:00Z')
        self.assertEqual(result['data']['category'], 'unsubscribe')
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM suppression_entries WHERE scope='company' AND key=?",
                         (str(company_id),)).fetchone()[0], 1)
        another = self.invoke('04-outreach-followup', 'contact-add',
            company_id=company_id, contact={'name': 'Sam', 'job_title': 'Engineer',
                'email': 'sam@example.org', 'source_url': 'https://example.org/team'})
        self.assertEqual(another['status'], 'failed')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM contacts').fetchone()[0], 1)
        attempted_draft = self.invoke('04-outreach-followup', 'draft',
            company_id=company_id, contact_id=person['contact_id'],
            draft={'subject': 'Hi', 'body': 'Hello'})
        self.assertEqual(attempted_draft['status'], 'failed')

    def test_invalid_email_type_is_rejected_cleanly(self):
        company_id = self.company()
        from services.core import contact
        with self.assertRaises(ValueError):
            contact(self.db, company_id, {'name': 'Alex', 'job_title': 'Buyer',
                'email': 42, 'source_url': 'https://example.org/team'})


if __name__ == '__main__':
    import unittest
    unittest.main()
