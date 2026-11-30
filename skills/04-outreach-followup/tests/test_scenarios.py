from tests.skill_scenario_fixture import SkillScenario


class OutreachScenarios(SkillScenario):
    def test_imported_quote_reply_creates_human_followup_once(self):
        reply = {'company_id': self.company_id, 'message_id': 'msg-quote-1',
                 'from_email': 'buyer@example.org', 'subject': 'Quote request',
                 'body': 'Please send a quote for industrial belts.',
                 'received_at': '2026-11-30T10:00:00Z'}
        first = self.invoke('04-outreach-followup', 'reply-import', **reply)
        second = self.invoke('04-outreach-followup', 'reply-import', **reply)
        self.assertEqual(first['data']['category'], 'quote')
        self.assertEqual(first['data']['reply_id'], second['data']['reply_id'])
        self.assertEqual(self.db.execute('SELECT count(*) FROM followup_tasks').fetchone()[0], 1)

    def test_unrecognized_sender_cannot_be_imported_as_customer_reply(self):
        result = self.invoke('04-outreach-followup', 'reply-import', company_id=self.company_id,
            message_id='msg-unknown', from_email='stranger@example.net', subject='Hi',
            body='Hello', received_at='2026-11-30T10:00:00Z')
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(self.db.execute('SELECT count(*) FROM inbound_replies').fetchone()[0], 0)

    def test_unsubscribe_reply_stops_contact(self):
        result = self.invoke('04-outreach-followup', 'reply-import', company_id=self.company_id,
            message_id='msg-stop-1', from_email='buyer@example.org', subject='Unsubscribe',
            body='Please remove me', received_at='2026-11-30T10:00:00Z')
        self.assertEqual(result['data']['category'], 'unsubscribe')
        self.assertEqual(self.db.execute('SELECT do_not_contact FROM contacts WHERE id=?',
                                         (self.contact_id,)).fetchone()[0], 1)

    def setUp(self):
        super().setUp()
        self.company_id = self.company()
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (self.company_id,))
        result = self.invoke('04-outreach-followup', 'contact-add', company_id=self.company_id,
            contact={'name': 'Buyer', 'job_title': 'Procurement', 'email': 'buyer@example.org',
                     'source_url': 'https://example.org/team'})
        self.contact_id = result['data']['contact_id']

    def draft(self):
        return self.invoke('04-outreach-followup', 'draft', company_id=self.company_id,
                           contact_id=self.contact_id,
                           draft={'subject': 'Industrial belts', 'body': 'Hello Buyer'})

    def test_normal_creates_pending_draft(self):
        self.assertEqual(self.draft()['data']['status'], 'pending')

    def test_exception_unapproved_draft_cannot_send(self):
        draft_id = self.draft()['data']['draft_id']
        result = self.invoke('04-outreach-followup', 'send', id=draft_id)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(self.db.execute('SELECT count(*) FROM email_activities').fetchone()[0], 0)

    def test_boundary_stopped_contact_cannot_get_draft(self):
        self.db.execute('UPDATE contacts SET do_not_contact=1 WHERE id=?', (self.contact_id,))
        self.assertEqual(self.draft()['status'], 'failed')
