"""S3-21: fixed business samples keep scoring repeatable."""

import json
from datetime import datetime, timezone
from pathlib import Path

from services import core
from services.scoring import calculate_scores
from tests.skill_scenario_fixture import SkillScenario


CASES = Path(__file__).parent / 'fixtures' / 'scoring_cases.json'


class ScoringDatasetTests(SkillScenario):
    def test_diverse_company_samples_have_stable_expected_results(self):
        cases = json.loads(CASES.read_text(encoding='utf-8'))
        icp_id = self.icp()
        as_of = datetime(2026, 11, 30, tzinfo=timezone.utc)
        for index, case in enumerate(cases):
            with self.subTest(case=case['name']):
                host = f'company-{index}.example.org'
                company_id = core.discover(self.db, icp_id, [{
                    'name': case['name'], 'website': f'https://{host}',
                    'source_url': f'https://directory.example.net/{index}',
                    'country': 'Germany', 'industry': 'Machinery'}])[0]['company_id']
                for position, evidence in enumerate(case['evidence']):
                    item = {**evidence, 'source_url': evidence.get('source_url')
                            or f'https://{host}/source-{position}'}
                    added = core.add_evidence(self.db, company_id, item)
                    if evidence.get('status') == 'contradicted':
                        core.review_negative_evidence(self.db, added['evidence_id'], 'Human')
                    else:
                        core.verify_evidence(self.db, added['evidence_id'], 'Human')
                first = calculate_scores(self.db, company_id, as_of=as_of)
                second = calculate_scores(self.db, company_id, as_of=as_of)
                self.assertEqual(first, second)
                self.assertEqual({key: first[key] for key in case['expected']},
                                 case['expected'])
                self.assertEqual(first['qualification_recommendation']['status'],
                                 case['expected_status'])


if __name__ == '__main__':
    import unittest
    unittest.main()
