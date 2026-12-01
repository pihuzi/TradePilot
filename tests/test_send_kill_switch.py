"""S4-06: persisted stop switch blocks newly claimed sends."""

from pathlib import Path
from unittest.mock import patch

from database import connect
from services import core
from tests.skill_scenario_fixture import SkillScenario


class SendKillSwitchTests(SkillScenario):
    def test_stop_persists_across_connections_and_resume_allows_send(self):
        company_id = self.company()
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (company_id,))
        person = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'name': 'Alex', 'job_title': 'Buyer', 'email': 'alex@example.org',
                     'source_url': 'https://example.org/team'})['data']
        self.invoke('04-outreach-followup', 'contact-verify',
                    id=person['contact_id'], reviewer='Human')
        draft = self.invoke('04-outreach-followup', 'draft', company_id=company_id,
            contact_id=person['contact_id'],
            draft={'subject': 'Industrial belt', 'body': 'Hello'})['data']
        self.invoke('04-outreach-followup', 'draft-approve',
                    id=draft['draft_id'], reviewer='Human')
        stopped = self.invoke('04-outreach-followup', 'send-stop', reviewer='Human')['data']
        self.assertTrue(stopped['stopped'])
        with connect(str(Path(self.temp.name) / 'scenario.db')) as second_db:
            with patch.object(core, 'submit_smtp') as transport:
                with self.assertRaisesRegex(ValueError, '停止'):
                    core.send(second_db, draft['draft_id'], 20)
                transport.assert_not_called()
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM send_tasks').fetchone()[0], 0)
        resumed = self.invoke('04-outreach-followup', 'send-resume', reviewer='Human')['data']
        self.assertFalse(resumed['stopped'])
        with patch.object(core, 'submit_smtp') as transport:
            self.assertEqual(core.send(self.db, draft['draft_id'], 20)['status'],
                             'submitted')
            transport.assert_called_once()


if __name__ == '__main__':
    import unittest
    unittest.main()
