"""S3-25: email origin, syntax and deliverability stay distinct."""

from services import core
from tests.skill_scenario_fixture import SkillScenario


class ContactEmailStatusTests(SkillScenario):
    def test_public_email_and_human_source_review_are_not_delivery_verification(self):
        company_id = self.company()
        added = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                     'source_url': 'https://example.org/team'})['data']
        before = core.report(self.db, company_id)['contacts'][0]
        self.assertEqual(before['email_format_status'], 'valid')
        self.assertEqual(before['email_source_status'], 'unverified')
        self.assertEqual(before['email_delivery_status'], 'unknown')
        self.invoke('04-outreach-followup', 'contact-verify',
                    id=added['contact_id'], reviewer='Human')
        after = core.report(self.db, company_id)['contacts'][0]
        self.assertEqual(after['email_source_status'], 'verified')
        self.assertEqual(after['email_delivery_status'], 'unknown')

    def test_delivery_verification_requires_explicit_recorded_result(self):
        company_id = self.company()
        added = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                     'source_url': 'https://example.org/team'})['data']
        result = self.invoke('04-outreach-followup', 'contact-delivery-record',
            id=added['contact_id'], status='deliverable',
            source='authorized_validator', reviewer='Human')['data']
        self.assertEqual(result['email_delivery_status'], 'deliverable')
        self.assertEqual(core.report(self.db, company_id)['contacts'][0]['email_delivery_status'],
                         'deliverable')
        self.db.execute('UPDATE contacts SET email=? WHERE id=?',
                        ('new@example.org', added['contact_id']))
        self.assertEqual(core.report(self.db, company_id)['contacts'][0]['email_delivery_status'],
                         'unknown')


if __name__ == '__main__':
    import unittest
    unittest.main()
