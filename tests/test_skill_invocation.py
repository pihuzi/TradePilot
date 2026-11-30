import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from database import connect
from skills.invoke import invoke_skill, SkillInvocationError


class SkillInvocation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / 'invoke.db'

    def tearDown(self):
        self.temp.cleanup()

    def request(self, task_id='task-invoke-1', skill='01-market-icp', **data):
        return {'schema_version': '1.0', 'task_id': task_id,
                'skill_name': skill, 'data': data, 'references': [],
                'approval_required': True}

    def test_invocation_records_and_returns_standard_result(self):
        request = self.request(operation='icp-create', profile={
            'supplier': 'Factory', 'product': 'Belt', 'application': 'Conveying',
            'countries': ['Germany'], 'industries': ['Machinery'], 'roles': ['Buyer']})
        with connect(self.db_path) as db:
            output = invoke_skill(db, request)
            self.assertEqual(output['status'], 'completed')
            self.assertEqual(output['task_id'], request['task_id'])
            self.assertEqual(output['data']['icp_id'], 1)
            self.assertEqual(db.execute('SELECT status FROM task_runs WHERE task_id=?',
                                        ('task-invoke-1',)).fetchone()[0], 'completed')
            record = db.execute('SELECT skill_name,status FROM skill_runs').fetchone()
            self.assertEqual(tuple(record), ('01-market-icp', 'completed'))

    def test_business_error_has_code_and_failed_run(self):
        with connect(self.db_path) as db:
            output = invoke_skill(db, self.request(skill='02-prospect-discovery',
                                                   operation='discover', icp_id=999,
                                                   candidates=[]))
            self.assertEqual(output['status'], 'failed')
            self.assertEqual(output['error']['code'], 'BUSINESS_RULE_ERROR')
            self.assertEqual(db.execute('SELECT status FROM skill_runs').fetchone()[0], 'failed')

    def test_mismatched_skill_operation_is_rejected_before_execution(self):
        with connect(self.db_path) as db:
            with self.assertRaises(SkillInvocationError) as caught:
                invoke_skill(db, self.request(operation='send', id=1))
            self.assertEqual(caught.exception.code, 'SKILL_MISMATCH')
            self.assertEqual(db.execute('SELECT count(*) FROM task_runs').fetchone()[0], 0)

    def test_cli_accepts_json_envelope(self):
        path = Path(self.temp.name) / 'input.json'
        path.write_text(json.dumps(self.request(operation='stats')), encoding='utf-8')
        request = json.loads(path.read_text())
        request['skill_name'] = '05-acquisition-intelligence'
        path.write_text(json.dumps(request), encoding='utf-8')
        result = subprocess.run([sys.executable, '-m', 'tradepilot', '--db', str(self.db_path),
                                 'skill-invoke', str(path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['status'], 'completed')


if __name__ == '__main__':
    unittest.main()
