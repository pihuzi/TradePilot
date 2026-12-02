"""Studio JEV structured advice across market, feedback and chat stages."""
import json
import unittest
from unittest.mock import patch

import chat_flow
import tradepilot as tp
from services.jev_structured import review_structured
from tests.skill_scenario_fixture import SkillScenario



class FakeStructured:
    name = 'studio_jev'
    calls = []

    def evaluate(self, state, questions, *, model=None):
        self.calls.append((state, questions, model))
        answers = {}
        for key, q in questions.items():
            kind = q['type']
            if kind == 'noul':
                answers[key] = {'type': kind, 'noul': 0.65}
            elif kind == 'choice':
                options = q['criteria']
                answers[key] = {'type': kind, 'choice': next(iter(options)),
                                'confidence': 0.8}
            else:
                answers[key] = {'type': kind, 'score': 1.2, 'confidence': 0.7}
        return {'model': model or 'jev-test', 'model_version': model or 'jev-test',
                'answers': answers, 'usage': {'input_tokens': 22, 'output_tokens': 3}}


class StructuredReviewTests(SkillScenario):
    def setUp(self):
        super().setUp()
        FakeStructured.calls = []

    def test_market_and_feedback_are_shadow_advice_with_audit_and_cache(self):
        cid = self.company()
        icp_id = self.db.execute('SELECT icp_id FROM companies WHERE id=?', (cid,)).fetchone()[0]
        profile = json.loads(self.db.execute('SELECT data FROM icp_profiles WHERE id=?', (icp_id,)).fetchone()[0])
        provider = FakeStructured()
        first = review_structured(self.db, 'market-icp', profile,
                                  provider=provider, model='jev-test')
        second = review_structured(self.db, 'market-icp', profile,
                                   provider=provider, model='jev-test')
        self.assertEqual(first['status'], 'pending_human_review')
        self.assertTrue(second['cached'])
        self.assertEqual(len(provider.calls), 1)
        self.assertEqual(set(provider.calls[0][0]),
                         {'product', 'application', 'countries', 'industries', 'roles'})
        self.assertEqual(self.db.execute('SELECT status FROM icp_profiles WHERE id=?',
                                         (icp_id,)).fetchone()[0], 'approved')
        with self.db:
            event_id = self.db.execute('''INSERT INTO conversion_events(company_id,event,note,created_at)
                VALUES(?,?,?,?)''', (cid, 'lost', 'Price concern: buyer@example.org', tp.now())).lastrowid
        feedback = review_structured(self.db, 'feedback',
            {'event': 'lost', 'note': 'Price concern: buyer@example.org'},
            company_id=cid, provider=provider, model='jev-test')
        self.assertEqual(feedback['status'], 'pending_human_review')
        self.assertNotIn('buyer@example.org', str(provider.calls[-1][0]))
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM conversion_events').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM jev_evaluations').fetchone()[0], 2)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM llm_usage').fetchone()[0], 2)
        self.assertNotIn('buyer@example.org', str(self.db.execute(
            'SELECT answers_json FROM jev_evaluations').fetchall()))

    def test_chat_intent_does_not_change_workflow_state(self):
        chat_flow.step(self.db, 'session-a', {'action': 'start'})
        with patch('services.jev_structured.JevProvider.from_environment',
                   return_value=FakeStructured()):
            result = chat_flow.step(self.db, 'session-a',
                {'action': 'classify-intent', 'message': '继续开发客户'})
        self.assertEqual(result['stage'], 'supplier')
        self.assertEqual(result['intent_advice']['status'], 'pending_human_review')
        self.assertEqual(chat_flow.get(self.db, 'session-a')['stage'], 'supplier')

    def test_without_studio_access_fails_closed(self):
        from providers.jev_provider import JevError
        with patch('services.jev_structured.JevProvider.from_environment',
                   side_effect=JevError('auth_missing')):
            result = review_structured(self.db, 'chat-intent', {'message': 'hello'})
        self.assertEqual(result['status'], 'manual_review_required')
        self.assertIsNone(result['answers'])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM jev_evaluations').fetchone()[0], 0)

    def test_five_stage_entry_points_share_one_studio_provider(self):
        cid = self.company()
        icp_id = self.db.execute('SELECT icp_id FROM companies WHERE id=?', (cid,)).fetchone()[0]
        with self.db:
            event_id = self.db.execute('''INSERT INTO conversion_events(company_id,event,note,created_at)
                VALUES(?,?,?,?)''', (cid, 'lost', 'Price concern', tp.now())).lastrowid
        provider = FakeStructured()
        with patch('services.jev_structured.JevProvider.from_environment', return_value=provider):
            market = self.invoke('01-market-icp', 'jev-review-icp', icp_id=icp_id, model='jev-test')
            feedback = self.invoke('05-acquisition-intelligence', 'jev-review-feedback',
                                   event_id=event_id, model='jev-test')
        self.assertEqual(market['data']['status'], 'pending_human_review')
        self.assertEqual(feedback['data']['status'], 'pending_human_review')
        self.assertEqual(set(provider.calls[0][1]),
                         {'industry_focus', 'application_clarity', 'needs_clarification'})
        self.assertEqual(set(provider.calls[1][1]),
                         {'feedback_type', 'reason_strength', 'needs_human_review'})
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM llm_usage').fetchone()[0], 2)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM jev_evaluations').fetchone()[0], 2)
        from services.token_monitor import usage_summary
        self.assertEqual(usage_summary(self.db)['cache_observed_items'], 2)

    def test_global_evaluation_migration_preserves_existing_company_rows(self):
        from migrations.jev_global_review_v38 import migrate
        cid = self.company()
        with self.db:
            self.db.execute('''INSERT INTO jev_evaluations(id,company_id,operation,template_id,
                template_version,requested_model,model_version,state_hash,rule_version,
                answers_json,status,expires_at,created_at,provider)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                ('legacy', cid, 'prospect_relevance', 'test', '1', 'jev-test',
                 'jev-test', 'digest', 'rule', '{}', 'completed', tp.now(), tp.now(), 'studio_jev'))
        migrate(self.db)
        self.assertEqual(self.db.execute('SELECT company_id FROM jev_evaluations WHERE id=?',
                                         ('legacy',)).fetchone()[0], cid)
        self.assertEqual(self.db.execute('PRAGMA foreign_key_check').fetchall(), [])


if __name__ == '__main__':
    unittest.main()
