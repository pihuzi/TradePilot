"""S3-24: contact source and collection time are auditable."""

from datetime import datetime

from services import core
from tests.skill_scenario_fixture import SkillScenario


class ContactSourceTests(SkillScenario):
    def test_new_contact_records_source_url_and_collection_time(self):
        company_id = self.company()
        result = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer',
                     'source_url': 'https://example.org/team'})['data']
        record = self.db.execute('SELECT source_url,source_collected_at FROM contacts WHERE id=?',
                                 (result['contact_id'],)).fetchone()
        self.assertEqual(record['source_url'], 'https://example.org/team')
        self.assertIsNotNone(datetime.fromisoformat(record['source_collected_at']).tzinfo)
        self.assertEqual(result['source_collected_at'], record['source_collected_at'])
        self.assertEqual(core.report(self.db, company_id)['contacts'][0]['source_collected_at'],
                         record['source_collected_at'])

    def test_contact_without_source_is_rejected(self):
        company_id = self.company()
        with self.assertRaises(ValueError):
            core.contact(self.db, company_id, {'name': 'Unknown', 'job_title': 'Buyer'})
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM contacts').fetchone()[0], 0)

    def test_historical_contact_time_remains_unknown(self):
        company_id = self.company()
        self.db.execute('''INSERT INTO contacts(company_id,name,job_title,source_url)
            VALUES(?,?,?,?)''', (company_id, 'Legacy', 'Buyer',
                                 'https://example.org/legacy'))
        self.assertIsNone(core.report(self.db, company_id)['contacts'][0]['source_collected_at'])


if __name__ == '__main__':
    import unittest
    unittest.main()
