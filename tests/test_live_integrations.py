"""Live provider boundaries use opted-in credentials and preserve source review."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import chat_flow
import tradepilot as tp
from providers.contacts import enrich_contacts
from providers.mailbox import sync_mailbox
from providers.email import submit_smtp
from skills.invoke import invoke_skill, SkillInvocationError


class Response:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


class LiveIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {'TRADEPILOT_SECRETS_DIR': str(self.root / 'secrets')})
        self.env.start()
        self.db = tp.connect(str(self.root / 'db.sqlite'))
        self.conversation = 'account-A'
        profile = tp.icp_create(self.db, {'supplier': 'Factory', 'product': 'Belt',
            'application': 'Conveyor', 'countries': ['Germany'],
            'industries': ['Machinery'], 'roles': ['Buyer']})
        tp.approve_icp(self.db, profile['icp_id'], 'Human')
        self.company_id = tp.discover(self.db, profile['icp_id'], [{
            'name': 'Example GmbH', 'website': 'https://example.org',
            'source_url': 'https://example.org/about'}])[0]['company_id']
        chat_flow.step(self.db, self.conversation, {'action': 'start'})

    def tearDown(self):
        self.db.close()
        self.env.stop()
        self.temp.cleanup()

    def configure(self, service, details, secret='test-secret'):
        for value in ('配置外部服务', service, details, secret, '确认启用'):
            chat_flow.step(self.db, self.conversation, {'action': 'message', 'value': value})

    def test_hunter_requires_opt_in_and_respects_call_limit(self):
        source = {'kind': 'hunter', 'conversation': self.conversation}
        with patch('urllib.request.urlopen') as request:
            with self.assertRaises(ValueError):
                enrich_contacts(self.db, self.company_id, source)
            request.assert_not_called()
        self.configure('Hunter', 'max_calls=1')
        payload = {'data': {'emails': [{'first_name': 'Alex', 'last_name': 'Doe',
            'position': 'Buyer', 'value': 'alex@example.org',
            'sources': [{'uri': 'https://example.org/team'}]}]}}
        with patch('urllib.request.urlopen', return_value=Response(payload)) as request:
            result = enrich_contacts(self.db, self.company_id, source)
            self.assertEqual(result['candidates'][0]['source_url'], 'https://example.org/team')
            self.assertEqual(result['candidates'][0]['email_source_status'], 'unverified')
            self.assertNotIn('test-secret', json.dumps(result))
            self.assertIn('api_key=test-secret', request.call_args.args[0].full_url)
            with self.assertRaises(ValueError):
                enrich_contacts(self.db, self.company_id, source)
            self.assertEqual(request.call_count, 1)
        usage = self.db.execute("SELECT provider,amount FROM call_usage WHERE provider='hunter'").fetchall()
        self.assertEqual(len(usage), 1)
        self.assertIsNone(usage[0]['amount'])

    def test_apollo_uses_source_profile_without_auto_saving_contacts(self):
        self.configure('Apollo', 'max_calls=2')
        payload = {'people': [{'first_name': 'Sam', 'last_name': 'Lee',
            'title': 'Engineer', 'email': 'sam@example.org',
            'linkedin_url': 'https://www.linkedin.com/in/sam-lee'}]}
        with patch('urllib.request.urlopen', return_value=Response(payload)):
            result = enrich_contacts(self.db, self.company_id,
                {'kind': 'apollo', 'conversation': self.conversation})
        self.assertEqual(result['candidates'][0]['role'], 'technical')
        self.assertEqual(self.db.execute('SELECT count(*) FROM contacts').fetchone()[0], 0)

    def test_imap_sync_needs_same_mailbox_and_imports_reply(self):
        self.configure('IMAP',
            'host=imap.example.org;port=993;mailbox=sales@example.org;user=sales@example.org;authorized_by=Owner')
        tp.contact(self.db, self.company_id, {'name': 'Alex', 'job_title': 'Buyer',
            'email': 'alex@example.org', 'source_url': 'https://example.org/team'})
        raw = (b'From: Alex <alex@example.org>\r\nTo: sales@example.org\r\n'
               b'Message-ID: <reply-1@example.org>\r\nDate: Tue, 01 Dec 2026 09:00:00 +0000\r\n'
               b'Subject: Re: Belt\r\n\r\nInterested in details')
        unrelated = (b'From: Other <other@example.net>\r\nTo: sales@example.org\r\n'
                     b'Message-ID: <other-1@example.net>\r\nDate: Tue, 01 Dec 2026 10:00:00 +0000\r\n'
                     b'Subject: Other\r\n\r\nUnrelated')
        malformed = (b'From: Alex <alex@example.org>\r\n'
                     b'Message-ID: <bad-date@example.org>\r\nSubject: Bad date\r\n\r\nIgnored')
        class IMAP:
            def __enter__(self): return self
            def __exit__(self, *_): return False
            def login(self, user, password): return 'OK', []
            def select(self, mailbox, readonly=True): return 'OK', [b'1']
            def search(self, *_): return 'OK', [b'1 2 3']
            def fetch(self, uid, *_):
                content = {b'1': raw, b'2': unrelated, b'3': malformed}[uid]
                return 'OK', [(b'1 (RFC822 {1})', content)]
        with patch('imaplib.IMAP4_SSL', return_value=IMAP()):
            with self.assertRaises(ValueError):
                sync_mailbox(self.db, self.company_id, {'kind': 'imap',
                    'conversation': self.conversation, 'mailbox': 'other@example.org',
                    'authorized_by': 'Owner'})
            result = sync_mailbox(self.db, self.company_id, {'kind': 'imap',
                'conversation': self.conversation, 'mailbox': 'sales@example.org',
                'authorized_by': 'Owner'})
        self.assertEqual(result['imported'], 1)
        self.assertEqual(result['skipped_unrelated'], 1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM inbound_replies').fetchone()[0], 1)

    def test_smtp_uses_only_confirmed_account_for_explicit_conversation(self):
        item = {'email': 'alex@example.org', 'subject': 'Hello', 'body': 'Message'}
        with self.assertRaises(ValueError):
            submit_smtp(self.db, item, conversation=self.conversation)
        self.configure('SMTP',
            'host=smtp.example.org;port=465;from=sales@example.org;user=sales@example.org;authorized_by=Owner',
            'smtp-app-password')
        sent = []
        class SMTP:
            def __enter__(self): return self
            def __exit__(self, *_): return False
            def login(self, user, password):
                self.assert_login = (user, password)
            def send_message(self, message): sent.append(message)
        fake = SMTP()
        with patch('providers.email.smtplib.SMTP_SSL', return_value=fake):
            submit_smtp(self.db, item, conversation=self.conversation)
        self.assertEqual(fake.assert_login, ('sales@example.org', 'smtp-app-password'))
        self.assertEqual(sent[0]['From'], 'sales@example.org')

    def test_skill_rejects_embedded_api_key_before_audit(self):
        request = {'schema_version': '1.0', 'task_id': 'secret-input',
            'skill_name': '04-outreach-followup', 'data': {
                'operation': 'contact-enrich', 'company_id': self.company_id,
                'source': {'kind': 'hunter', 'api_key': 'unsafe-key'}},
            'references': [], 'approval_required': True}
        with self.assertRaises(SkillInvocationError):
            invoke_skill(self.db, request)
        self.assertEqual(self.db.execute('SELECT count(*) FROM skill_runs').fetchone()[0], 1)
        self.assertNotIn('unsafe-key', repr([tuple(row) for row in
            self.db.execute('SELECT * FROM skill_runs')]))


if __name__ == '__main__':
    unittest.main()
