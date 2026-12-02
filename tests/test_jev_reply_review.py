"""JEV reply review is advisory and retains traceable reply identity."""

from unittest.mock import patch

from tests.skill_scenario_fixture import SkillScenario


class FakeReplyJev:
    name = 'studio_jev'
    calls = 0

    def evaluate(self, state, questions, *, model=None):
        type(self).calls += 1
        assert set(questions) == {'reply_intent', 'requires_human_attention',
                                  'followup_action'}
        assert 'alice@example.org' not in str(state)
        return {'model': 'jev-2026-11', 'model_version': 'jev-2026-11',
                'answers': {'reply_intent': {'type': 'choice', 'choice': 'quotation_request',
                    'confidence': 0.95, 'probabilities': {
                        'quotation_request': 0.95, 'rejection': 0.02, 'other': 0.03}},
                    'requires_human_attention': {'type': 'noul', 'noul': 0.98},
                    'followup_action': {'type': 'choice', 'choice': 'human_review',
                        'confidence': 0.9, 'probabilities': {
                            'human_review': 0.9, 'draft_response': 0.08,
                            'no_contact': 0.02}}},
                'usage': {'input_tokens': 20, 'output_tokens': 2}, 'cost': None}


class JevReplyReviewTests(SkillScenario):
    def test_shadow_review_is_cached_and_does_not_change_imported_category(self):
        from services.jev_reply_review import review_reply
        FakeReplyJev.calls = 0
        company_id = self.company()
        contact = self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'job_title': 'Buyer', 'email': 'alice@example.org',
                     'source_url': 'https://example.org/team'})['data']
        reply = self.invoke('04-outreach-followup', 'reply-import', company_id=company_id,
            message_id='reply-1', from_email='alice@example.org', subject='Pricing',
            body='Please send pricing to alice@example.org',
            received_at='2026-12-02T01:00:00Z')['data']
        before = self.db.execute('SELECT category FROM inbound_replies WHERE id=?',
                                 (reply['reply_id'],)).fetchone()[0]
        first = review_reply(self.db, reply['reply_id'], provider=FakeReplyJev(),
                             model='jev-2026-11')
        second = review_reply(self.db, reply['reply_id'], provider=FakeReplyJev(),
                              model='jev-2026-11')
        self.assertEqual(first['status'], 'pending_human_review')
        self.assertEqual(first['answers']['reply_intent']['choice'], 'quotation_request')
        self.assertTrue(second['cached'])
        self.assertEqual(FakeReplyJev.calls, 1)
        self.assertEqual(self.db.execute('SELECT reply_id FROM jev_evaluations').fetchone()[0],
                         reply['reply_id'])
        self.assertEqual(self.db.execute('SELECT category FROM inbound_replies WHERE id=?',
                                        (reply['reply_id'],)).fetchone()[0], before)

    def test_reply_cache_isolated_by_provider(self):
        from services.jev_reply_review import review_reply
        class AnotherReplyJev(FakeReplyJev):
            name = 'another_jev'

        company_id = self.company()
        self.invoke('04-outreach-followup', 'contact-add', company_id=company_id,
            contact={'job_title': 'Buyer', 'email': 'alice@example.org',
                     'source_url': 'https://example.org/team'})
        reply = self.invoke('04-outreach-followup', 'reply-import', company_id=company_id,
            message_id='reply-provider', from_email='alice@example.org', subject='Info',
            body='Please send details', received_at='2026-12-02T01:00:00Z')['data']
        first = review_reply(self.db, reply['reply_id'], provider=FakeReplyJev(),
                             model='jev-2026-11')
        second = review_reply(self.db, reply['reply_id'], provider=AnotherReplyJev(),
                              model='jev-2026-11')
        self.assertFalse(first['cached'])
        self.assertFalse(second['cached'])


if __name__ == '__main__':
    import unittest
    unittest.main()
