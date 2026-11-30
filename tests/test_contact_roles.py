"""S3-23: contact role classification is traceable to the title."""

from services import core
from tests.skill_scenario_fixture import SkillScenario


class ContactRoleTests(SkillScenario):
    def test_contact_roles_and_basis_are_visible_in_company_report(self):
        company_id = self.company()
        cases = [('Senior Buyer', 'procurement'),
                 ('Process Engineer', 'technical'),
                 ('Managing Director', 'management'),
                 ('Sales Manager', 'sales'), ('Specialist', 'unknown')]
        for name, expected in cases:
            result = self.invoke('04-outreach-followup', 'contact-add',
                company_id=company_id, contact={'name': name,
                    'job_title': name, 'source_url': 'https://example.org/team'})['data']
            self.assertEqual(result['role'], expected)
            self.assertEqual(result['role_basis']['job_title'], name)
        contacts = core.report(self.db, company_id)['contacts']
        self.assertEqual([item['role'] for item in contacts],
                         [expected for _, expected in cases])
        self.assertTrue(all(item['role_basis']['job_title'] == item['job_title']
                            for item in contacts))


if __name__ == '__main__':
    import unittest
    unittest.main()
