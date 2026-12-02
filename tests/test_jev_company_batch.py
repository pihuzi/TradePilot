"""A bounded company batch keeps identities and retries only unsuccessful work."""

from tests.skill_scenario_fixture import SkillScenario
from tests.test_jev_company_review import FakeJev
from providers.jev_provider import JevError


class JevCompanyBatchTests(SkillScenario):
    def test_reuses_successful_company_and_keeps_each_result_identified(self):
        from services.jev_company_batch import review_company_batch
        first_id = self.company()
        second_id = self.company()
        FakeJev.calls = 0
        first = review_company_batch(self.db, [first_id, second_id],
                                     provider=FakeJev(), model='jev-2026-11', batch_size=1)
        second = review_company_batch(self.db, [first_id, second_id],
                                      provider=FakeJev(), model='jev-2026-11', batch_size=2)
        self.assertEqual([item['company_id'] for item in first['results']],
                         [first_id, second_id])
        self.assertEqual(first['processed'], 2)
        self.assertEqual(second['cached'], 2)
        self.assertEqual(FakeJev.calls, 2)

    def test_rejects_duplicate_and_unbounded_input(self):
        from services.jev_company_batch import review_company_batch
        company_id = self.company()
        for ids in ([company_id, company_id], list(range(21)), []):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                review_company_batch(self.db, ids, provider=FakeJev(), model='jev-2026-11')

    def test_retry_only_calls_previously_failed_company(self):
        from services.jev_company_batch import review_company_batch
        first_id, second_id = self.company(), self.company()

        class FlakyJev(FakeJev):
            calls = 0
            def evaluate(self, state, questions, *, model=None):
                type(self).calls += 1
                if type(self).calls == 2:
                    raise JevError('network_error')
                return FakeJev().evaluate(state, questions, model=model)

        provider = FlakyJev()
        first = review_company_batch(self.db, [first_id, second_id],
                                     provider=provider, model='jev-2026-11')
        retry = review_company_batch(self.db, [first_id, second_id],
                                     provider=provider, model='jev-2026-11')
        self.assertEqual(first['manual_review_required'], 1)
        self.assertTrue(retry['results'][0]['cached'])
        self.assertFalse(retry['results'][1]['cached'])
        self.assertEqual(FlakyJev.calls, 3)
