from tests.skill_scenario_fixture import SkillScenario


class OutreachScenarios(SkillScenario):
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
