"""JEV company review is a cached, auditable suggestion with no business side effect."""

from tests.skill_scenario_fixture import SkillScenario
from unittest.mock import patch


class FakeJev:
    name = 'studio_jev'
    calls = 0

    def evaluate(self, state, questions, *, model=None):
        type(self).calls += 1
        assert set(questions) == {'relevant', 'company_type', 'product_match',
                                  'evidence_support', 'purchase_signal'}
        return {'model': 'jev-2026-11', 'model_version': 'jev-2026-11',
                'answers': {
                    'relevant': {'type': 'noul', 'noul': 0.92},
                    'company_type': {'type': 'choice', 'choice': 'manufacturer',
                                     'confidence': 0.91, 'probabilities': {
                                         'manufacturer': 0.91, 'distributor': 0.04,
                                         'integrator': 0.03, 'other': 0.02}},
                    'product_match': {'type': 'score', 'score': 3.6,
                                      'confidence': 0.86, 'probabilities': {
                                          '0': 0.01, '1': 0.02, '2': 0.05,
                                          '3': 0.20, '4': 0.72}},
                    'evidence_support': {'type': 'noul', 'noul': 0.72},
                    'purchase_signal': {'type': 'choice', 'choice': 'none',
                        'confidence': 0.8, 'probabilities': {
                            'explicit': 0.05, 'ambiguous': 0.15, 'none': 0.8}}},
                'usage': {'input_tokens': 40, 'output_tokens': 4}, 'cost': None}


class JevCompanyReviewTests(SkillScenario):
    def setUp(self):
        super().setUp()
        FakeJev.calls = 0

    def test_review_batches_questions_and_reuses_identical_result(self):
        from services.jev_company_review import review_company
        company_id = self.company()
        before = self.db.execute('SELECT status FROM companies WHERE id=?', (company_id,)).fetchone()[0]
        first = review_company(self.db, company_id, provider=FakeJev(), model='jev-2026-11')
        second = review_company(self.db, company_id, provider=FakeJev(), model='jev-2026-11')
        self.assertEqual(first['status'], 'pending_human_review')
        self.assertEqual(first['answers']['company_type']['choice'], 'manufacturer')
        self.assertEqual(set(first['answers']), {'relevant', 'company_type', 'product_match',
                                                 'evidence_support', 'purchase_signal'})
        self.assertFalse(first['cached'])
        self.assertTrue(second['cached'])
        self.assertEqual(FakeJev.calls, 1)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM jev_evaluations').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM llm_usage').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT status FROM companies WHERE id=?',
                                         (company_id,)).fetchone()[0], before)

    def test_new_verified_evidence_invalidates_cached_review(self):
        from services.jev_company_review import review_company
        company_id = self.company()
        review_company(self.db, company_id, provider=FakeJev(), model='jev-2026-11')
        evidence_id = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Belts', 'excerpt': 'We make industrial belts',
                      'source_url': 'https://example.org/products'})['data']['evidence_id']
        self.invoke('03-prospect-research', 'evidence-verify', id=evidence_id, reviewer='Human')
        result = review_company(self.db, company_id, provider=FakeJev(), model='jev-2026-11')
        self.assertFalse(result['cached'])
        self.assertEqual(FakeJev.calls, 2)

    def test_skill_exposes_advisory_without_changing_qualification(self):
        company_id = self.company()
        with patch('services.jev_company_review.JevProvider.from_environment',
                   return_value=FakeJev()):
            result = self.invoke('02-prospect-discovery', 'jev-review-company',
                                 company_id=company_id, model='jev-2026-11')
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['data']['status'], 'pending_human_review')
        self.assertEqual(self.db.execute('SELECT status FROM companies WHERE id=?',
                                        (company_id,)).fetchone()[0], 'discovered')

    def test_studio_unavailable_requires_manual_review(self):
        from services.jev_company_review import review_company
        from providers.jev_provider import JevError
        company_id = self.company()
        with patch('services.jev_company_review.JevProvider.from_environment',
                   side_effect=JevError('auth_missing')):
            result = review_company(self.db, company_id)
        self.assertEqual(result['status'], 'manual_review_required')
        self.assertIsNone(result['answers'])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM jev_evaluations').fetchone()[0], 0)

    def test_same_model_from_different_provider_does_not_share_cache(self):
        from services.jev_company_review import review_company
        class AnotherJev(FakeJev):
            name = 'another_jev'

        company_id = self.company()
        first = review_company(self.db, company_id, provider=FakeJev(), model='jev-2026-11')
        second = review_company(self.db, company_id, provider=AnotherJev(), model='jev-2026-11')
        self.assertFalse(first['cached'])
        self.assertFalse(second['cached'])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM jev_evaluations').fetchone()[0], 2)


if __name__ == '__main__':
    import unittest
    unittest.main()
