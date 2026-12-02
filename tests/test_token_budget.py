"""Exact budgets require the provider's own tokenizer, never a character ratio."""
import unittest


class TokenBudgetTests(unittest.TestCase):
    def test_budget_counts_full_request_and_refuses_unknown_tokenizer(self):
        from services.token_budget import check_budget
        class Counter:
            def count_input_tokens(self, state, questions, *, model=None):
                self.seen = (state, questions, model)
                return 17
        counter = Counter()
        result = check_budget({'text': '中文'}, {'q': {'type': 'noul'}},
                              provider=counter, model='jev-version', max_tokens=20)
        self.assertEqual(result['input_tokens'], 17)
        self.assertEqual(counter.seen[1], {'q': {'type': 'noul'}})
        with self.assertRaises(ValueError):
            check_budget({}, {}, provider=counter, max_tokens=10)
        with self.assertRaises(ValueError):
            check_budget({}, {}, provider=object(), max_tokens=20)
        result = check_budget({}, {}, provider=object())
        self.assertIsNone(result['input_tokens'])
        self.assertFalse(result['exact'])
