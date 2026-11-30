"""S3-22: company contacts are separate records with isolated ownership."""

from services import core
from tests.skill_scenario_fixture import SkillScenario


class ContactModelTests(SkillScenario):
    def test_one_company_has_multiple_independent_contacts(self):
        company_id = self.company()
        first = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer',
                     'source_url': 'https://example.org/team/alex'})['data']
        second = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Sam', 'job_title': 'Engineer',
                     'source_url': 'https://example.org/team/sam'})['data']
        self.assertNotEqual(first['contact_id'], second['contact_id'])
        contacts = core.report(self.db, company_id)['contacts']
        self.assertEqual({item['name'] for item in contacts}, {'Alex', 'Sam'})
        other = core.discover(self.db, self.db.execute('SELECT icp_id FROM companies WHERE id=?',
            (company_id,)).fetchone()['icp_id'], [{'name': 'Other GmbH',
                'website': 'https://other.example.net',
                'source_url': 'https://directory.example.net/other'}])[0]['company_id']
        self.assertEqual(core.report(self.db, other)['contacts'], [])


if __name__ == '__main__':
    import unittest
    unittest.main()
