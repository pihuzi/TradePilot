"""S4-19: compare observed outcomes across versions of one supplier's ICP."""

from services.icp_effectiveness import icp_version_effectiveness
from tests.skill_scenario_fixture import SkillScenario, PROFILE


def create_sent_companies(scenario, icp_id, count, positive=0):
    for index in range(count):
        company_id = scenario.invoke('02-prospect-discovery', 'discover', icp_id=icp_id,
            candidates=[{'name': f'Company {icp_id}-{index}',
                'website': f'https://v{icp_id}-{index}.example.org',
                'source_url': f'https://v{icp_id}-{index}.example.org'}])['data']['items'][0]['company_id']
        scenario.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (company_id,))
        contact_id = scenario.db.execute('''INSERT INTO contacts
            (company_id,job_title,source_url) VALUES(?,?,?)''',
            (company_id, 'Buyer', 'https://example.org')).lastrowid
        draft_id = scenario.db.execute('''INSERT INTO outreach_drafts
            (company_id,contact_id,subject,body,created_at) VALUES(?,?,?,?,?)''',
            (company_id, contact_id, 'Hello', 'Message',
             '2026-12-01T00:00:00Z')).lastrowid
        scenario.db.execute('''INSERT INTO email_activities
            (draft_id,status,created_at) VALUES(?,?,?)''',
            (draft_id, 'sent', '2026-12-01T00:00:00Z'))
        if index < positive:
            scenario.db.execute('''INSERT INTO conversion_events
                (company_id,event,created_at) VALUES(?,?,?)''',
                (company_id, 'reply_positive', '2026-12-01T00:00:00Z'))


class ICPEffectivenessTests(SkillScenario):
    def test_compares_versions_and_marks_unique_observed_leader(self):
        first = self.icp()
        second = self.invoke('01-market-icp', 'icp-create', profile=PROFILE)['data']['icp_id']
        self.invoke('01-market-icp', 'icp-approve', id=second, reviewer='Human')
        create_sent_companies(self, first, 5, positive=1)
        create_sent_companies(self, second, 5, positive=3)
        rows = icp_version_effectiveness(self.db)
        self.assertEqual([(row['version'], row['positive_reply_rate']) for row in rows],
                         [(1, 0.2), (2, 0.6)])
        self.assertEqual([row['assessment'] for row in rows],
                         ['measured', 'observed_leader'])
        report = self.invoke('05-acquisition-intelligence', 'report-acquisition')['data']
        self.assertEqual(report['icp_version_effectiveness'], rows)

    def test_insufficient_sample_is_not_declared_effective(self):
        first = self.icp()
        second = self.invoke('01-market-icp', 'icp-create', profile=PROFILE)['data']['icp_id']
        self.invoke('01-market-icp', 'icp-approve', id=second, reviewer='Human')
        create_sent_companies(self, first, 5, positive=1)
        create_sent_companies(self, second, 1, positive=1)
        rows = icp_version_effectiveness(self.db)
        self.assertEqual(rows[1]['assessment'], 'sample_insufficient')
        self.assertEqual(rows[0]['assessment'], 'observed_leader')


if __name__ == '__main__':
    import unittest
    unittest.main()
