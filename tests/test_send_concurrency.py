"""S4-05: in-flight sends reserve quota across SQLite connections."""

import threading
from pathlib import Path
from unittest.mock import patch

from database import connect
from services import core
from tests.skill_scenario_fixture import SkillScenario


class SendConcurrencyTests(SkillScenario):
    def test_in_flight_task_occupies_daily_limit(self):
        company_id = self.company()
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (company_id,))
        drafts = []
        for index in range(2):
            person = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
                contact={'name': f'Buyer {index}', 'job_title': 'Buyer',
                    'email': f'buyer{index}@example.org',
                    'source_url': f'https://example.org/team/{index}'})['data']
            self.invoke('04-outreach-followup', 'contact-verify',
                        id=person['contact_id'], reviewer='Human')
            draft = self.invoke('04-outreach-followup', 'draft', company_id=company_id,
                contact_id=person['contact_id'],
                draft={'subject': 'Industrial belt', 'body': 'Hello'})['data']
            self.invoke('04-outreach-followup', 'draft-approve',
                        id=draft['draft_id'], reviewer='Human')
            drafts.append(draft['draft_id'])
        self.db.commit()
        db_path = str(Path(self.temp.name) / 'scenario.db')
        entered = threading.Event()
        release = threading.Event()
        outcomes = []
        calls = []

        def transport(db, item):
            calls.append(item['id'])
            entered.set()
            release.wait(timeout=5)

        def first_send():
            with connect(db_path) as db:
                outcomes.append(core.send(db, drafts[0], 1))

        with patch.object(core, 'submit_smtp', side_effect=transport):
            worker = threading.Thread(target=first_send)
            worker.start()
            try:
                self.assertTrue(entered.wait(timeout=5))
                with connect(db_path) as second_db:
                    with self.assertRaisesRegex(ValueError, '上限'):
                        core.send(second_db, drafts[1], 1)
            finally:
                release.set()
                worker.join(timeout=5)
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(calls, [drafts[0]])


if __name__ == '__main__':
    import unittest
    unittest.main()
