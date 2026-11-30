"""S3-13: every extracted profile statement points to exact evidence text."""

from tests.skill_scenario_fixture import SkillScenario


class EvidenceExtractorTests(SkillScenario):
    def test_profile_item_gets_exact_excerpt_url_and_evidence_id(self):
        from services.profile_evidence import record_profile_evidence
        company_id = self.company()
        profile = {'products': [{'value': 'PU conveyor belts',
            'excerpt': 'PU conveyor belts', 'source_url': 'https://example.org/products',
            'status': 'observed_unverified'}], 'services': [], 'processes': [],
            'equipment': [], 'industries': [], 'country': None}
        links = record_profile_evidence(self.db, company_id, profile)
        self.assertEqual(len(links), 1)
        record = self.db.execute('''SELECT excerpt,source_url,evidence_category,
            verification FROM evidence_records WHERE id=?''', (links[0]['evidence_id'],)).fetchone()
        self.assertEqual(tuple(record), ('PU conveyor belts',
            'https://example.org/products', 'product', 'unverified'))
        self.assertEqual(links[0]['field'], 'products')

    def test_repeated_extraction_reuses_same_evidence(self):
        from services.profile_evidence import record_profile_evidence
        company_id = self.company()
        profile = {'products': [{'value': 'PU conveyor belts',
            'excerpt': 'PU conveyor belts', 'source_url': 'https://example.org/products',
            'status': 'observed_unverified'}]}
        first = record_profile_evidence(self.db, company_id, profile)
        second = record_profile_evidence(self.db, company_id, profile)
        self.assertEqual(first[0]['evidence_id'], second[0]['evidence_id'])

    def test_claim_without_source_is_rejected(self):
        from services.profile_evidence import record_profile_evidence
        with self.assertRaises(ValueError):
            record_profile_evidence(self.db, self.company(), {'products': [
                {'value': 'PU belt', 'excerpt': 'PU belt', 'status': 'observed_unverified'}]})


if __name__ == '__main__':
    import unittest
    unittest.main()
