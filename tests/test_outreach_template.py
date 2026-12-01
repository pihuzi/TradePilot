"""S4-02: generated outreach quotes reviewed evidence and needs approval."""

from tests.skill_scenario_fixture import SkillScenario


class OutreachTemplateTests(SkillScenario):
    def test_template_uses_product_contact_company_and_verified_excerpt(self):
        company_id = self.company()
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (company_id,))
        person = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                     'source_url': 'https://example.org/team'})['data']
        evidence = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Conveying line', 'excerpt': 'Conveying systems for food plants',
                'source_url': 'https://example.org/applications'})['data']
        self.invoke('03-prospect-research', 'evidence-verify',
                    id=evidence['evidence_id'], reviewer='Human')
        result = self.invoke('04-outreach-followup', 'draft-generate',
            company_id=company_id, contact_id=person['contact_id'],
            evidence_ids=[evidence['evidence_id']])['data']
        self.assertEqual(result['status'], 'pending')
        self.assertIn('Industrial belt', result['subject'])
        for phrase in ('Alex', 'Example GmbH', 'Conveying systems for food plants',
                       'https://example.org/applications'):
            self.assertIn(phrase, result['body'])
        self.assertEqual(self.db.execute('SELECT status FROM outreach_drafts WHERE id=?',
                         (result['draft_id'],)).fetchone()[0], 'pending')

    def test_unverified_evidence_cannot_enter_generated_message(self):
        company_id = self.company()
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (company_id,))
        person = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer',
                     'source_url': 'https://example.org/team'})['data']
        evidence = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Unverified claim', 'excerpt': 'Secret demand',
                'source_url': 'https://example.org/news'})['data']
        result = self.invoke('04-outreach-followup', 'draft-generate',
            company_id=company_id, contact_id=person['contact_id'],
            evidence_ids=[evidence['evidence_id']])
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM outreach_drafts').fetchone()[0], 0)


if __name__ == '__main__':
    import unittest
    unittest.main()
