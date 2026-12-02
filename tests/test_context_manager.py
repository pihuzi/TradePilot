"""Send only scoped company evidence to the model, with provenance and budget."""

from tests.skill_scenario_fixture import SkillScenario


class ContextManagerTests(SkillScenario):
    def test_company_context_uses_verified_evidence_and_reports_delta(self):
        from services.context_manager import company_context
        company_id = self.company()
        first = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Makes belts', 'excerpt': 'We manufacture industrial belts',
                      'source_url': 'https://example.org/products'})['data']['evidence_id']
        self.invoke('03-prospect-research', 'evidence-verify', id=first, reviewer='Human')
        self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Private guess', 'excerpt': 'Unverified secret',
                      'source_url': 'https://example.org/guess'})
        first_context = company_context(self.db, company_id, 'prospect_relevance', persist=True)
        self.assertEqual(first_context['evidence_refs'], [first])
        self.assertEqual(first_context['new_evidence_refs'], [first])
        self.assertEqual(first_context['state']['evidence'][0]['excerpt'],
                         'We manufacture industrial belts')
        self.assertNotIn('Unverified secret', str(first_context))
        self.assertNotIn('email', first_context['state'])
        second_context = company_context(self.db, company_id, 'prospect_relevance', persist=True)
        self.assertEqual(second_context['new_evidence_refs'], [])
        self.assertEqual(first_context['context_hash'], second_context['context_hash'])
        self.assertEqual(second_context['state']['evidence'], [])
        self.assertEqual(second_context['state']['historical_evidence'][0]['id'], first)
        self.assertEqual(second_context['state']['historical_evidence'][0]['source_url'],
                         'https://example.org/products')
        self.assertNotIn('excerpt', second_context['state']['historical_evidence'][0])
        saved = self.db.execute('SELECT context_refs_json FROM context_snapshots ORDER BY rowid DESC LIMIT 1').fetchone()[0]
        self.assertIn('historical_summary', saved)

    def test_next_context_sends_only_new_evidence_with_prior_summary(self):
        from services.context_manager import company_context
        company_id = self.company()
        first = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Makes belts', 'excerpt': 'Our belt production line',
                      'source_url': 'https://example.org/a'})['data']['evidence_id']
        self.invoke('03-prospect-research', 'evidence-verify', id=first, reviewer='Human')
        company_context(self.db, company_id, 'prospect_relevance', persist=True)
        second = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Supplies conveyors', 'excerpt': 'Conveyor integration service',
                      'source_url': 'https://example.org/b'})['data']['evidence_id']
        self.invoke('03-prospect-research', 'evidence-verify', id=second, reviewer='Human')
        state = company_context(self.db, company_id, 'prospect_relevance')['state']
        self.assertEqual([item['id'] for item in state['evidence']], [second])
        self.assertEqual([item['id'] for item in state['historical_evidence']], [first])
        self.assertNotIn('Our belt production line', str(state))

    def test_budget_rejects_without_losing_key_evidence(self):
        from services.context_manager import company_context
        company_id = self.company()
        evidence_id = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Long', 'excerpt': 'A' * 2000,
                      'source_url': 'https://example.org/long'})['data']['evidence_id']
        self.invoke('03-prospect-research', 'evidence-verify', id=evidence_id, reviewer='Human')
        with self.assertRaises(ValueError):
            company_context(self.db, company_id, 'prospect_relevance', max_chars=100)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM context_snapshots').fetchone()[0], 0)

    def test_personal_email_in_evidence_is_removed_from_model_state(self):
        from services.context_manager import company_context
        company_id = self.company()
        evidence_id = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Contact Alice',
                      'excerpt': 'Please contact alice@example.org about belts',
                      'source_url': 'https://example.org/products'})['data']['evidence_id']
        self.invoke('03-prospect-research', 'evidence-verify', id=evidence_id, reviewer='Human')
        state = company_context(self.db, company_id, 'prospect_relevance')['state']
        self.assertNotIn('alice@example.org', str(state))
        self.assertIn('[redacted-email]', state['evidence'][0]['excerpt'])


if __name__ == '__main__':
    import unittest
    unittest.main()
