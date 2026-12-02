"""The normal chat entry chooses one Skill without executing model advice."""

import unittest

from services.chat_router import route_chat_input


class ChatRouterTests(unittest.TestCase):
    def test_stage_messages_select_each_business_skill(self):
        for stage, expected in (
            ('supplier', '01-market-icp'),
            ('candidate_choice', '02-prospect-discovery'),
            ('evidence_choice', '03-prospect-research'),
            ('draft_choice', '04-outreach-followup'),
            ('export', '05-acquisition-intelligence'),
        ):
            with self.subTest(stage=stage):
                payload, route = route_chat_input({'action': 'message', 'value': '继续填写'}, stage)
                self.assertEqual(payload['action'], 'reply')
                self.assertEqual(route['skill_name'], expected)
                self.assertEqual(route['intent'], 'stage_reply')

    def test_unclear_approval_selects_advice_without_approval(self):
        payload, route = route_chat_input(
            {'action': 'message', 'value': '帮我确认吧'}, 'qualification_review')
        self.assertEqual(payload['action'], 'classify-intent')
        self.assertTrue(payload['clarify_approval'])
        self.assertEqual(route['decision'], 'clarify')
        self.assertEqual(route['skill_name'], '01-market-icp')

    def test_progress_query_reads_state_without_business_skill(self):
        payload, route = route_chat_input(
            {'action': 'message', 'value': '查看进度'}, 'evidence_choice')
        self.assertEqual(payload['action'], 'status')
        self.assertIsNone(route['skill_name'])


if __name__ == '__main__':
    unittest.main()
