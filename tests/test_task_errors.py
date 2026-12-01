import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tradepilot as tp
import wizard
from unittest.mock import patch


class TaskErrors(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'errors.db')
        self.cli = [sys.executable, str(Path(tp.__file__)), '--db', self.path]

    def tearDown(self):
        self.tmp.cleanup()

    def test_failed_command_records_reason_and_explicit_retry_chain(self):
        missing = str(Path(self.tmp.name) / 'missing.json')
        first = subprocess.run([*self.cli, 'icp-create', missing], capture_output=True, text=True)
        self.assertEqual(first.returncode, 1)
        with sqlite3.connect(self.path) as db:
            task = db.execute('''SELECT task_id,error_type,failure_reason,retry_count
                FROM task_runs''').fetchone()
            self.assertEqual(task[1], 'FileNotFoundError')
            self.assertIn('missing.json', task[2])
            self.assertEqual(task[3], 0)
        second = subprocess.run([*self.cli, '--retry-of', task[0], 'icp-create', missing],
                                capture_output=True, text=True)
        self.assertEqual(second.returncode, 1)
        with sqlite3.connect(self.path) as db:
            retry = db.execute('''SELECT retry_of_task_id,retry_count,status
                FROM task_runs WHERE task_id!=?''', (task[0],)).fetchone()
            self.assertEqual(retry, (task[0], 1, 'failed'))
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 29)

    def test_retry_rejects_other_command_and_send(self):
        first = subprocess.run([*self.cli, 'icp-create', 'missing.json'],
                               capture_output=True, text=True)
        self.assertEqual(first.returncode, 1)
        with sqlite3.connect(self.path) as db:
            task_id = db.execute('SELECT task_id FROM task_runs').fetchone()[0]
        wrong = subprocess.run([*self.cli, '--retry-of', task_id, 'stats'],
                               capture_output=True, text=True)
        self.assertEqual(wrong.returncode, 1)
        self.assertIn('重试', wrong.stderr)
        send = subprocess.run([*self.cli, '--retry-of', task_id, 'send', '1'],
                              capture_output=True, text=True)
        self.assertEqual(send.returncode, 1)

    def test_guided_input_failure_records_reason(self):
        with tp.connect(self.path) as db:
            with patch('builtins.input', return_value='invalid.pdf'):
                session = wizard.run(db, output=Path(self.tmp.name) / 'out')
            self.assertEqual(session['stage'], 'profile')
            task = db.execute('''SELECT status,error_type,failure_reason FROM task_runs''').fetchone()
            self.assertEqual(task['status'], 'failed')
            self.assertEqual(task['error_type'], 'ValueError')
            self.assertIn('.txt/.md/.json', task['failure_reason'])


if __name__ == '__main__':
    unittest.main()
