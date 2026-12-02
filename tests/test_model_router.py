"""Uncalibrated JEV results never authorize high-risk business transitions."""

import unittest


class ModelRouterTests(unittest.TestCase):
    def test_rule_operations_do_not_call_jev(self):
        from services.model_router import route_operation
        decision = route_operation('send', answer={'confidence': 1.0})
        self.assertEqual(decision['engine'], 'rules')
        self.assertEqual(decision['action'], 'existing_approval_gate')
        self.assertEqual(route_operation('chat.step')['engine'], 'rules')
        self.assertEqual(route_operation('email_composition')['engine'], 'studio_agent')

    def test_uncalibrated_and_low_confidence_go_to_review(self):
        from services.model_router import route_operation
        decision = route_operation('prospect_relevance',
                                   answer={'confidence': 0.99}, calibrated=False)
        self.assertEqual(decision['action'], 'human_review')
        low = route_operation('prospect_relevance',
                              answer={'confidence': 0.3}, calibrated=True, threshold=0.8)
        self.assertEqual(low['action'], 'human_review')
        self.assertEqual(low['policy_version'], 'token-routing-v1')

    def test_unvalidated_threshold_cannot_enable_automatic_branch(self):
        from services.model_router import route_operation
        with self.assertRaises(ValueError):
            route_operation('prospect_relevance', answer={'confidence': 0.9},
                            calibrated=True, threshold=0.8)


if __name__ == '__main__':
    unittest.main()
