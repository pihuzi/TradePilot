"""S3-19: stale publication reduces evidence confidence."""

from datetime import datetime, timezone

from services.scoring import calculate_scores
from tests.skill_scenario_fixture import SkillScenario


class ScoringFreshnessTests(SkillScenario):
    def test_stale_verified_source_has_lower_confidence_than_current_source(self):
        company_id = self.company()
        old = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Industrial belt range', 'excerpt': 'Old catalog',
                'source_url': 'https://example.org/old',
                'published_at': '2020-01-01T00:00:00Z'})['data']
        self.invoke('03-prospect-research', 'evidence-verify',
                    id=old['evidence_id'], reviewer='Human')
        as_of = datetime(2026, 11, 30, tzinfo=timezone.utc)
        stale = calculate_scores(self.db, company_id, as_of=as_of)
        self.assertEqual(stale['evidence_freshness'][0]['status'], 'stale')
        self.db.execute('UPDATE evidence_records SET published_at=? WHERE id=?',
                        ('2026-11-01T00:00:00Z', old['evidence_id']))
        current = calculate_scores(self.db, company_id, as_of=as_of)
        self.assertEqual(stale['evidence_confidence'], 20)
        self.assertEqual(current['evidence_confidence'], 50)
        self.assertEqual(current['evidence_freshness'][0]['status'], 'current')


if __name__ == '__main__':
    import unittest
    unittest.main()
