"""S3-08: discovery records preserve strategy, providers, outcomes and failure."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from database import connect
from services.core import icp_create, candidate_add
from providers.discovery_contract import DiscoveryProvider, register_provider
from tests.skill_scenario_fixture import SkillScenario


class DiscoveryRunTests(SkillScenario):
    def test_completed_run_reconstructs_query_sources_and_candidate_ids(self):
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=self.icp(),
            sources=[{'type': 'directory', 'items': [{'name': 'Example GmbH',
                'website': 'https://example.org', 'country': 'Germany',
                'source_url': 'https://directory.example.org/a',
                'discovery_reason': 'Machinery listing'}]}])
        self.assertEqual(result['status'], 'completed')
        run = self.db.execute('SELECT * FROM discovery_runs').fetchone()
        self.assertEqual(run['task_id'], result['task_id'])
        self.assertEqual(run['status'], 'completed')
        self.assertIn('"Germany"', json.loads(run['strategy_json'])['query'])
        self.assertEqual(json.loads(run['providers_json']), ['directory_import'])
        saved = json.loads(run['results_json'])
        self.assertEqual(saved['candidate_ids'], [result['data']['candidates'][0]['candidate_id']])
        self.assertEqual(saved['findings'][0]['source_url'], 'https://directory.example.org/a')

    def test_provider_error_keeps_failed_discovery_run(self):
        class FailingProvider(DiscoveryProvider):
            name = 'failed_source'
            source_type = 'search'

            def search(self, query, filters, limit):
                raise OSError('service unavailable')

        register_provider('s3_08_failure', lambda source: FailingProvider())
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=self.icp(),
                             sources=[{'type': 's3_08_failure'}])
        self.assertEqual(result['status'], 'failed')
        run = self.db.execute('SELECT status,error_code,finished_at FROM discovery_runs').fetchone()
        self.assertEqual(tuple(run)[:2], ('failed', 'PROVIDER_FAILURE'))
        self.assertIsNotNone(run['finished_at'])

    def test_v18_database_upgrades_without_losing_candidates(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'legacy.db'
            with connect(str(path)) as db:
                icp_id = icp_create(db, {'supplier': 'Factory', 'product': 'Belt',
                    'application': 'Conveying', 'countries': ['Germany'],
                    'industries': ['Machinery'], 'roles': ['Buyer']})['icp_id']
                candidate_add(db, icp_id, {'name': 'Legacy GmbH',
                    'source_url': 'https://directory.example.org/legacy'})
                db.execute('DROP TABLE discovery_runs')
                db.execute('PRAGMA user_version=18')
            with connect(str(path)) as db:
                self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 30)
                self.assertEqual(db.execute('SELECT count(*) FROM discovery_runs').fetchone()[0], 0)
                self.assertEqual(db.execute('SELECT count(*) FROM prospect_candidates').fetchone()[0], 1)
            self.assertTrue(Path(str(path) + '.pre-discovery-runs-v19.bak').exists())


if __name__ == '__main__':
    unittest.main()
