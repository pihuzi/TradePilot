"""S4-10: authorized mailbox providers import replies through one Skill."""

from tests.skill_scenario_fixture import SkillScenario
from providers.mailbox import AdapterMailboxProvider, register_mailbox_provider


class MailboxSyncTests(SkillScenario):
    def test_local_authorized_mailbox_imports_and_deduplicates_reply(self):
        company_id = self.company()
        self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                     'source_url': 'https://example.org/team'})
        source = {'kind': 'local_mailbox', 'mailbox': 'sales@example.com',
                  'authorized_by': 'Human', 'items': [{
                      'message_id': 'mailbox-1', 'from_email': 'alex@example.org',
                      'subject': 'Re: Industrial belt', 'body': 'Interested in details',
                      'received_at': '2026-12-01T09:00:00Z'}]}
        first = self.invoke('04-outreach-followup', 'mailbox-sync',
                            company_id=company_id, source=source)['data']
        second = self.invoke('04-outreach-followup', 'mailbox-sync',
                             company_id=company_id, source=source)['data']
        self.assertEqual(first['imported'], 1)
        self.assertEqual(second['duplicates'], 1)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM inbound_replies').fetchone()[0], 1)

    def test_mailbox_requires_explicit_authorization(self):
        company_id = self.company()
        result = self.invoke('04-outreach-followup', 'mailbox-sync',
            company_id=company_id, source={'kind': 'local_mailbox',
                'mailbox': 'sales@example.com', 'items': []})
        self.assertEqual(result['status'], 'failed')

    def test_configured_imap_style_adapter_uses_same_skill_contract(self):
        class ExportAdapter:
            def fetch(self, mailbox, limit):
                return [{'message_id': 'imap-1', 'from_email': 'alex@example.org',
                         'subject': 'Details', 'body': 'Interested',
                         'received_at': '2026-12-01T09:00:00Z'}][:limit]

        company_id = self.company()
        self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                     'source_url': 'https://example.org/team'})
        register_mailbox_provider('test_imap', lambda source:
                                  AdapterMailboxProvider('test_imap', ExportAdapter()))
        result = self.invoke('04-outreach-followup', 'mailbox-sync',
            company_id=company_id, source={'kind': 'test_imap',
                'mailbox': 'sales@example.com', 'authorized_by': 'Human'})['data']
        self.assertEqual(result['imported'], 1)
        self.assertEqual(result['provider'], 'test_imap')


if __name__ == '__main__':
    import unittest
    unittest.main()
