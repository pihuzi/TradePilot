import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config.settings import load_settings
import tradepilot as tp


ICP = {'supplier': 'Factory', 'product': 'Belt', 'application': 'Conveying',
       'countries': ['Germany'], 'industries': ['Machinery'], 'roles': ['Buyer']}


class Configuration(unittest.TestCase):
    def test_settings_loads_options_without_exposing_secrets(self):
        settings = load_settings({'TRADEPILOT_DB': '/tmp/tradepilot-example.db',
            'TRADEPILOT_MODEL': 'example-model', 'TRADEPILOT_PROVIDER_API_KEY': 'secret-value',
            'TRADEPILOT_MAX_PROVIDER_BUDGET': '3.5', 'SMTP_PASSWORD': 'smtp-secret',
            'SMTP_PORT': '587', 'TRADEPILOT_STOP': '1'})
        self.assertEqual(settings.db_path, '/tmp/tradepilot-example.db')
        self.assertEqual(settings.model, 'example-model')
        self.assertEqual(settings.max_provider_budget, 3.5)
        self.assertEqual(settings.smtp_port, 587)
        self.assertTrue(settings.stop)
        self.assertNotIn('secret-value', repr(settings))
        self.assertNotIn('smtp-secret', repr(settings))

    def test_invalid_budget_is_rejected(self):
        with self.assertRaises(ValueError):
            load_settings({'TRADEPILOT_MAX_PROVIDER_BUDGET': '-1'})

    def test_cli_reports_invalid_configuration_without_traceback(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, 'TRADEPILOT_MAX_PROVIDER_BUDGET': '-1'}
            result = subprocess.run([sys.executable, str(Path(tp.__file__)), '--db',
                str(Path(folder) / 'test.db'), 'stats'], capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 1)
            self.assertIn('预算', result.stderr)
            self.assertNotIn('Traceback', result.stderr)

    def test_configured_budget_limits_paid_authorization(self):
        with tempfile.TemporaryDirectory() as folder:
            with tp.connect(str(Path(folder) / 'test.db')) as db:
                icp = tp.icp_create(db, ICP)['icp_id']
                tp.approve_icp(db, icp, 'Alice')
                company = tp.discover(db, icp, [{'name': 'Example', 'website': 'https://example.org',
                    'source_url': 'https://example.org/about', 'country': 'Germany',
                    'industry': 'Machinery'}])[0]['company_id']
                evidence = tp.add_evidence(db, company, {'claim': 'Product',
                    'excerpt': 'We manufacture belts for conveying', 'source_url': 'https://example.org/products',
                    'source_type': 'official_website', 'related_icp_criteria': [
                        {'key': 'product', 'value': 'Belt'},
                        {'key': 'application', 'value': 'Conveying'},
                        {'key': 'company_types', 'value': 'manufacturer'}]})
                tp.verify_evidence(db, evidence['evidence_id'], 'Alice')
                tp.assess(db, company)
                tp.qualify(db, company, 'Alice', 'qualified')
                with patch.dict(os.environ, {'TRADEPILOT_MAX_PROVIDER_BUDGET': '2'}):
                    with self.assertRaisesRegex(ValueError, '预算'):
                        tp.enrichment(db, company, 'vendor', 'company', 3, 10, 'Alice')


if __name__ == '__main__':
    unittest.main()
