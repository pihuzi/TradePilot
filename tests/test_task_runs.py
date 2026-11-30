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


class TaskRuns(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'tasks.db')

    def tearDown(self):
        self.tmp.cleanup()

    def test_chat_calls_have_distinct_tasks_with_same_business_run(self):
        with tp.connect(self.path) as db:
            first = chat_flow.step(db, 'conversation-A', {'action': 'start'})
            second = chat_flow.step(db, 'conversation-A', {'action': 'status'})
            self.assertEqual(first['run_id'], second['run_id'])
            self.assertNotEqual(first['task_id'], second['task_id'])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM task_runs WHERE status='completed'").fetchone()[0], 2)
            with self.assertRaises(ValueError):
                chat_flow.step(db, 'conversation-A', {'action': 'reply', 'value': ''})
            self.assertEqual(db.execute("SELECT COUNT(*) FROM task_runs WHERE status='failed'").fetchone()[0], 1)

    def test_cli_command_records_queryable_task(self):
        profile = Path(self.tmp.name) / 'icp.json'
        profile.write_text(json.dumps({'supplier': 'Factory', 'product': 'Belt',
            'application': 'Conveying', 'countries': ['Germany'],
            'industries': ['Machinery'], 'roles': ['Buyer']}), encoding='utf-8')
        result = subprocess.run([sys.executable, str(Path(tp.__file__)), '--db', self.path,
                                 'icp-create', str(profile)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        with sqlite3.connect(self.path) as db:
            task = db.execute('SELECT task_id,task_type,status,created_at,finished_at FROM task_runs').fetchone()
            self.assertIsNotNone(task)
            self.assertTrue(task[0])
            self.assertEqual(task[1:3], ('cli.icp-create', 'completed'))
            self.assertTrue(task[3] and task[4])
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 19)

    def test_wizard_resume_has_new_task_for_same_business_run(self):
        with tp.connect(self.path) as db:
            with patch('builtins.input', side_effect=KeyboardInterrupt):
                first = wizard.run(db, output=Path(self.tmp.name) / 'out')
            with patch('builtins.input', side_effect=KeyboardInterrupt):
                second = wizard.run(db, output=Path(self.tmp.name) / 'out')
            self.assertEqual(first['id'], second['id'])
            self.assertNotEqual(first['task_id'], second['task_id'])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM task_runs WHERE task_type='wizard.run'").fetchone()[0], 2)

    def test_failed_cli_command_keeps_failure_record(self):
        result = subprocess.run([sys.executable, str(Path(tp.__file__)), '--db', self.path,
                                 'icp-create', str(Path(self.tmp.name) / 'missing.json')],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('''SELECT task_type,status FROM task_runs''').fetchone(),
                             ('cli.icp-create', 'failed'))


if __name__ == '__main__':
    unittest.main()
