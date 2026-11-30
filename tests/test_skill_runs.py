import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import chat_flow
import tradepilot as tp
import wizard
from unittest.mock import patch


class SkillRuns(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'skills.db')

    def tearDown(self):
        self.tmp.cleanup()

    def test_cli_skill_run_links_task_and_keeps_input_output(self):
        profile = Path(self.tmp.name) / 'icp.json'
        profile.write_text(json.dumps({'supplier': 'Factory', 'product': 'Belt',
            'application': 'Conveying', 'countries': ['Germany'],
            'industries': ['Machinery'], 'roles': ['Buyer']}), encoding='utf-8')
        result = subprocess.run([sys.executable, str(Path(tp.__file__)), '--db', self.path,
                                 'icp-create', str(profile)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        with sqlite3.connect(self.path) as db:
            rec = db.execute('''SELECT s.task_id,s.skill_name,s.input_json,s.output_json,s.status,
                t.task_type FROM skill_runs AS s JOIN task_runs AS t USING(task_id)''').fetchone()
            self.assertEqual(rec[1], '01-market-icp')
            self.assertEqual(rec[4:6], ('completed', 'cli.icp-create'))
            self.assertEqual(json.loads(rec[2])['file'], str(profile))
            self.assertEqual(json.loads(rec[3])['icp_id'], json.loads(result.stdout)['icp_id'])
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 16)

    def test_chat_reply_records_stage_and_failure(self):
        with tp.connect(self.path) as db:
            chat_flow.step(db, 'conversation-A', {'action': 'start'})
            with self.assertRaises(ValueError):
                chat_flow.step(db, 'conversation-A', {'action': 'reply', 'value': ''})
            rows = db.execute('''SELECT skill_name,status,input_json,task_id
                FROM skill_runs ORDER BY created_at, rowid''').fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual([row[1] for row in rows], ['completed', 'failed'])
            self.assertEqual(json.loads(rows[1][2])['stage'], 'supplier')
            self.assertNotEqual(rows[0][3], rows[1][3])

    def test_wizard_stage_is_linked_to_task(self):
        with tp.connect(self.path) as db:
            with patch('builtins.input', side_effect=KeyboardInterrupt):
                session = wizard.run(db, output=Path(self.tmp.name) / 'out')
            record = db.execute('''SELECT task_id,skill_name,status,input_json,output_json
                FROM skill_runs''').fetchone()
            self.assertIsNotNone(record)
            self.assertEqual(record[0], session['task_id'])
            self.assertEqual(record[1:3], ('01-market-icp', 'completed'))
            self.assertEqual(json.loads(record[3])['stage'], 'profile')
            self.assertEqual(json.loads(record[4])['stage'], 'profile')


if __name__ == '__main__':
    unittest.main()
