"""S3-04: public signals are attributed leads, never buying intent."""

from tests.skill_scenario_fixture import SkillScenario


class SignalProviderTests(SkillScenario):
    def test_four_signal_types_are_linked_to_candidate_with_source(self):
        icp_id = self.icp()
        types = ('hiring', 'expansion', 'procurement_notice', 'product_change')
        items = [{'name': 'Example GmbH', 'website': 'https://example.org',
                  'country': 'Germany', 'signal_type': kind,
                  'signal_text': f'Public {kind} notice',
                  'source_url': f'https://example.org/news/{kind}',
                  'observed_at': '2026-11-30T10:00:00Z'} for kind in types]
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=icp_id,
                             sources=[{'type': 'signal', 'items': items}])
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(len(result['data']['candidates']), 1)
        records = self.db.execute('''SELECT signal_type,source_url FROM candidate_signals
            ORDER BY signal_type''').fetchall()
        self.assertEqual({row[0] for row in records}, set(types))
        self.assertEqual(self.db.execute('SELECT count(*) FROM companies').fetchone()[0], 0)

    def test_signal_without_identity_or_url_is_rejected(self):
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=self.icp(),
            sources=[{'type': 'signal', 'items': [{'signal_type': 'hiring',
                'signal_text': 'Recruiting', 'observed_at': '2026-11-30T10:00:00Z'}]}])
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(self.db.execute('SELECT count(*) FROM candidate_signals').fetchone()[0], 0)

    def test_signal_does_not_claim_purchase_intent(self):
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=self.icp(),
            sources=[{'type': 'signal', 'items': [{'name': 'Example GmbH',
                'source_url': 'https://example.org/jobs', 'signal_type': 'hiring',
                'signal_text': 'Hiring engineers', 'observed_at': '2026-11-30T10:00:00Z'}]}])
        self.assertEqual(result['status'], 'completed')
        reason = self.db.execute('SELECT discovery_reason FROM candidate_sources').fetchone()[0]
        self.assertIn('research lead', reason)
        self.assertNotIn('purchase intent confirmed', reason)


if __name__ == '__main__':
    import unittest
    unittest.main()
