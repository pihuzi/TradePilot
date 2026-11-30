from tests.skill_scenario_fixture import SkillScenario


class IntelligenceScenarios(SkillScenario):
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
