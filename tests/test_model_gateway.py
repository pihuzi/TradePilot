"""Token plan M1: the gateway audits model calls without storing private input."""

from tests.skill_scenario_fixture import SkillScenario
from unittest.mock import patch


class FakeProvider:
    name = 'studio_jev'

    def evaluate(self, state, questions, *, model=None):
        return {'model': model or 'jev-latest', 'model_version': 'jev-2026-11',
                'answers': {'relevant': {'value': True, 'confidence': 0.9}},
                'usage': {'input_tokens': 12, 'output_tokens': 2, 'cached_tokens': 0},
                'cost': None}


class FailingProvider(FakeProvider):
    def evaluate(self, state, questions, *, model=None):
        raise RuntimeError('secret-password-123')


class ModelGatewayTests(SkillScenario):
    def test_usage_is_attributed_and_private_state_is_not_persisted(self):
        from services.model_gateway import ModelGateway
        from services.token_monitor import usage_summary

        company_id = self.company()
        gateway = ModelGateway(self.db, FakeProvider())
        result = gateway.evaluate(
            {'email': 'alice@example.org', 'secret': 'secret-password-123'},
            {'relevant': {'type': 'noul', 'instructions': 'Relevant?'}},
            operation='prospect_relevance', skill_name='02-prospect-discovery',
            company_id=company_id, task_id='test-task-1')
        self.assertTrue(result['answers']['relevant']['value'])
        row = self.db.execute('SELECT * FROM llm_usage').fetchone()
        self.assertEqual((row['provider'], row['model_version'], row['input_tokens']),
                         ('studio_jev', 'jev-2026-11', 12))
        self.assertEqual((row['company_id'], row['skill_name'], row['operation']),
                         (company_id, '02-prospect-discovery', 'prospect_relevance'))
        summary = usage_summary(self.db, company_id=company_id)
        self.assertEqual(summary['input_tokens'], 12)
        self.assertEqual(summary['unknown_cost_calls'], 1)
        self.assertIsNone(summary['total_cost'])
        self.assertEqual(summary['by_skill']['02-prospect-discovery']['calls'], 1)
        self.assertEqual(summary['by_company'][str(company_id)]['input_tokens'], 12)
        self.assertIsNone(summary['cache_hit_rate'])
        dumped = '\n'.join(str(tuple(row)) for row in self.db.execute('SELECT * FROM llm_usage'))
        self.assertNotIn('alice@example.org', dumped)
        self.assertNotIn('secret-password-123', dumped)

    def test_failure_audit_never_saves_provider_error_text(self):
        from services.model_gateway import ModelGateway
        gateway = ModelGateway(self.db, FailingProvider())
        with self.assertRaises(RuntimeError) as raised:
            gateway.evaluate({'secret': 'secret-password-123'},
                {'relevant': {'type': 'noul'}}, operation='prospect_relevance',
                skill_name='02-prospect-discovery')
        self.assertNotIn('secret-password-123', str(raised.exception))
        row = self.db.execute('SELECT * FROM llm_usage').fetchone()
        self.assertEqual(row['status'], 'failed')
        self.assertNotIn('secret-password-123', str(tuple(row)))

    def test_cache_rate_uses_completed_jev_skill_invocations(self):
        from services.token_monitor import usage_summary
        from tests.test_jev_company_review import FakeJev
        company_id = self.company()
        with patch('services.jev_company_review.JevProvider.from_environment',
                   return_value=FakeJev()):
            for _ in range(2):
                result = self.invoke('02-prospect-discovery', 'jev-review-company',
                                     company_id=company_id, model='jev-2026-11')
                self.assertEqual(result['status'], 'completed')
        summary = usage_summary(self.db, company_id=company_id)
        self.assertEqual(summary['cache_hit_rate'], 0.5)
        self.assertEqual(summary['cache_observed_items'], 2)


if __name__ == '__main__':
    import unittest
    unittest.main()
