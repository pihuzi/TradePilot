import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tradepilot as tp
from task_runtime import begin_task, finish_task
from call_costs import record_usage, task_cost


ICP = {'supplier': 'Factory', 'product': 'Belt', 'application': 'Conveying',
       'countries': ['Germany'], 'industries': ['Machinery'], 'roles': ['Buyer']}


class CallCosts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / 'costs.db')

    def tearDown(self):
        self.tmp.cleanup()

    def test_single_task_summary_separates_known_and_unknown_cost(self):
        with tp.connect(self.path) as db:
            task_id = begin_task(db, 'test.usage')
            record_usage(db, provider='model_api', model='example-model',
                         call_count=2, input_units=100, output_units=50, amount=1.25)
            record_usage(db, provider='directory_api', call_count=1, amount=None)
            record_usage(db, provider='regional_api', call_count=1, amount=2, currency='EUR')
            finish_task(db, task_id, 'completed')
            summary = task_cost(db, task_id)
            self.assertEqual(summary['call_count'], 4)
            self.assertEqual(summary['known_cost'], 1.25)
            self.assertEqual(summary['unknown_cost_calls'], 1)
            self.assertEqual(summary['known_cost_by_currency'], {'EUR': 2, 'USD': 1.25})
            self.assertEqual(summary['providers'], ['directory_api', 'model_api', 'regional_api'])
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 21)
        result = subprocess.run([sys.executable, str(Path(tp.__file__)), '--db', self.path,
                                 'task-cost', task_id], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['known_cost'], 1.25)

    def test_search_records_real_provider_call_without_invented_price(self):
        with tp.connect(self.path) as db:
            icp = tp.icp_create(db, ICP)['icp_id']
            tp.approve_icp(db, icp, 'Alice')
            task_id = begin_task(db, 'cli.search')
            class Response:
                def __enter__(self): return self
                def __exit__(self, *args): return False
                def read(self, size): return b'<rss><channel/></rss>'
            with patch.object(tp.urllib.request.OpenerDirector, 'open', return_value=Response()):
                tp.search_candidates(db, icp, 1)
            finish_task(db, task_id, 'completed')
            summary = task_cost(db, task_id)
            self.assertEqual(summary['call_count'], 1)
            self.assertEqual(summary['unknown_cost_calls'], 1)
            self.assertEqual(summary['providers'], ['bing_rss'])

    def test_failed_search_attempt_is_counted(self):
        with tp.connect(self.path) as db:
            icp = tp.icp_create(db, ICP)['icp_id']
            tp.approve_icp(db, icp, 'Alice')
            task_id = begin_task(db, 'cli.search')
            with patch.object(tp.urllib.request.OpenerDirector, 'open', side_effect=OSError('network unavailable')):
                with self.assertRaises(OSError):
                    tp.search_candidates(db, icp, 1)
            finish_task(db, task_id, 'failed', OSError('network unavailable'))
            self.assertEqual(task_cost(db, task_id)['call_count'], 1)


if __name__ == '__main__':
    unittest.main()
