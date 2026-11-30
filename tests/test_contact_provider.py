"""S3-26: replace contact sources without changing the business Skill."""

from tests.skill_scenario_fixture import SkillScenario
from providers.contacts import AdapterContactProvider, register_contact_provider


class ContactProviderTests(SkillScenario):
    def test_vendor_can_be_replaced_behind_same_skill_operation(self):
        class ExportAdapter:
            def enrich(self, company, limit):
                return [{'name': 'Sam', 'job_title': 'Engineer',
                         'source_url': company['website'] + '/team'}][:limit]

        company_id = self.company()
        for vendor in ('test_apollo_export', 'test_hunter_export'):
            register_contact_provider(vendor, lambda source, name=vendor:
                AdapterContactProvider(name, ExportAdapter()))
            result = self.invoke('04-outreach-followup', 'contact-enrich',
                company_id=company_id, source={'kind': vendor})['data']
            self.assertEqual(result['provider'], vendor)
            self.assertEqual(result['candidates'][0]['role'], 'technical')

    def test_local_provider_returns_traceable_unverified_candidates(self):
        company_id = self.company()
        result = self.invoke('04-outreach-followup', 'contact-enrich',
            company_id=company_id, source={'kind': 'local_contacts', 'items': [{
                'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                'source_url': 'https://example.org/team'}]})
        self.assertEqual(result['status'], 'completed')
        candidate = result['data']['candidates'][0]
        self.assertEqual(candidate['role'], 'procurement')
        self.assertEqual(candidate['email_delivery_status'], 'unknown')
        self.assertEqual(candidate['email_source_status'], 'unverified')
        self.assertEqual(candidate['source_url'], 'https://example.org/team')
        self.assertTrue(candidate['source_collected_at'])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM contacts').fetchone()[0], 0)

    def test_missing_contact_source_is_rejected(self):
        company_id = self.company()
        result = self.invoke('04-outreach-followup', 'contact-enrich',
            company_id=company_id, source={'kind': 'local_contacts', 'items': [{
                'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org'}]})
        self.assertEqual(result['status'], 'failed')

    def test_apollo_and_hunter_reserve_explicit_unconfigured_boundary(self):
        company_id = self.company()
        for kind in ('apollo', 'hunter'):
            result = self.invoke('04-outreach-followup', 'contact-enrich',
                company_id=company_id, source={'kind': kind})
            self.assertEqual(result['status'], 'failed')
            self.assertIn('未配置', result['error']['message'])


if __name__ == '__main__':
    import unittest
    unittest.main()
