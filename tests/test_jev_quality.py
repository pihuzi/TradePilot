"""Human labels can measure shadow decisions without enabling automatic routing."""

from tests.test_jev_company_review import FakeJev
from tests.skill_scenario_fixture import SkillScenario


class JevQualityTests(SkillScenario):
    def test_reports_confusion_and_binary_thresholds_from_saved_answers(self):
        from services.jev_company_review import review_company
        from services.jev_quality import evaluate_labels
        result = review_company(self.db, self.company(), provider=FakeJev(),
                                model='jev-2026-11')
        labels = [
            {'evaluation_id': result['evaluation_id'], 'question': 'company_type',
             'expected': 'manufacturer'},
            {'evaluation_id': result['evaluation_id'], 'question': 'purchase_signal',
             'expected': 'ambiguous'},
            {'evaluation_id': result['evaluation_id'], 'question': 'evidence_support',
             'expected': True},
        ]
        report = evaluate_labels(self.db, labels)
        self.assertEqual(report['sample_count'], 3)
        self.assertEqual(report['questions']['company_type']['accuracy'], 1.0)
        self.assertEqual(report['questions']['purchase_signal']['confusion']['ambiguous']['none'], 1)
        self.assertEqual(report['questions']['evidence_support']['thresholds']['0.7']['true_positive'], 1)
        self.assertFalse(report['routing_enabled'])

    def test_rejects_unknown_question_and_duplicate_label(self):
        from services.jev_company_review import review_company
        from services.jev_quality import evaluate_labels
        result = review_company(self.db, self.company(), provider=FakeJev(),
                                model='jev-2026-11')
        label = {'evaluation_id': result['evaluation_id'], 'question': 'company_type',
                 'expected': 'manufacturer'}
        with self.assertRaises(ValueError):
            evaluate_labels(self.db, [label, label])
        with self.assertRaises(ValueError):
            evaluate_labels(self.db, [{**label, 'question': 'does_not_exist'}])
