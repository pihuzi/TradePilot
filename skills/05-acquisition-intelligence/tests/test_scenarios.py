from tests.skill_scenario_fixture import SkillScenario


class IntelligenceScenarios(SkillScenario):
    def test_acquisition_report_uses_real_funnel_and_cost_records(self):
        from services.intelligence import acquisition_report
        company_id = self.company()
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (company_id,))
        self.db.execute("INSERT INTO conversion_events(company_id,event,created_at) VALUES(?,'opportunity','2026-11-30T00:00:00Z')", (company_id,))
        self.db.execute("INSERT INTO cost_records(company_id,provider,amount,created_at) VALUES(?,'test',4.0,'2026-11-30T00:00:00Z')", (company_id,))
        result = acquisition_report(self.db)
        self.assertEqual(result['funnel']['qualified'], 1)
        self.assertEqual(result['funnel']['opportunities'], 1)
        self.assertEqual(result['cost']['per_qualified'], 4.0)
        self.assertEqual(result['icp_suggestions'][0]['status'], 'pending_review')

    def test_report_counts_recorded_reply_and_source_quality(self):
        company_id = self.company()
        icp_id = self.db.execute('SELECT icp_id FROM companies WHERE id=?', (company_id,)).fetchone()[0]
        candidate = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=icp_id,
            sources=[{'type': 'directory', 'items': [{'name': 'Example GmbH',
                'website': 'https://example.org', 'source_url': 'https://directory.example.org/1',
                'discovery_reason': 'Machinery listing'}]}])
        candidate_id = candidate['data']['candidates'][0]['candidate_id']
        self.db.execute("UPDATE prospect_candidates SET status='promoted',promoted_company_id=?,reviewer='Human',reviewed_at='2026-11-30T00:00:00Z' WHERE id=?", (company_id, candidate_id))
        self.db.execute("UPDATE companies SET status='qualified' WHERE id=?", (company_id,))
        self.invoke('05-acquisition-intelligence', 'feedback', company_id=company_id,
                    event='reply_positive', note='Interested')
        result = self.invoke('05-acquisition-intelligence', 'report-acquisition', icp_id=icp_id)
        self.assertEqual(result['data']['funnel']['replied'], 1)
        self.assertEqual(result['data']['source_quality'][0]['qualified_rate'], 1.0)

    def test_normal_positive_feedback_creates_followup(self):
        company_id = self.company()
        result = self.invoke('05-acquisition-intelligence', 'feedback', company_id=company_id,
                             event='reply_positive', note='Interested')
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(self.db.execute('SELECT count(*) FROM followup_tasks').fetchone()[0], 1)

    def test_exception_invalid_feedback_event_is_rejected(self):
        result = self.invoke('05-acquisition-intelligence', 'feedback',
                             company_id=self.company(), event='fabricated_conversion')
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(self.db.execute('SELECT count(*) FROM conversion_events').fetchone()[0], 0)

    def test_boundary_zero_sends_has_no_reply_rate(self):
        result = self.invoke('05-acquisition-intelligence', 'stats')
        self.assertEqual(result['status'], 'completed')
        self.assertIsNone(result['data']['reply_rate'])
