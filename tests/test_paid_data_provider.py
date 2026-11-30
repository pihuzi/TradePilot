"""S3-05: paid discovery adapters require scoped approval and record cost."""

import unittest

from providers.paid_data import PaidDataProvider, authorize_paid_discovery
from tests.skill_scenario_fixture import SkillScenario


class FakeTradeAdapter:
    def search(self, query, filters, limit):
        return {'items': [{'name': 'Trade GmbH', 'source_type': 'paid_data',
            'source_url': 'https://data.example.org/companies/trade',
            'discovery_reason': 'Trade database listing'}],
            'amount': 1.25, 'currency': 'USD'}


class PaidDataProviderTests(SkillScenario):
    def test_registered_paid_adapter_runs_through_discovery_skill(self):
        from providers.discovery_contract import register_provider

        icp_id = self.icp()
        approval_id = authorize_paid_discovery(self.db, icp_id, 'trade_vendor', 2.0, 'Human')
        register_provider('trade_vendor_test', lambda source: PaidDataProvider(
            self.db, icp_id, 'trade_vendor', FakeTradeAdapter(), approval_id=approval_id))
        result = self.invoke('02-prospect-discovery', 'discover-sources', icp_id=icp_id,
                             sources=[{'type': 'trade_vendor_test'}])
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(len(result['data']['candidates']), 1)
        self.assertEqual(self.db.execute('SELECT provider FROM candidate_sources').fetchone()[0],
                         'trade_vendor')

    def test_approved_adapter_returns_candidates_and_records_actual_cost(self):
        icp_id = self.icp()
        approval_id = authorize_paid_discovery(self.db, icp_id, 'trade_vendor', 2.0, 'Human')
        provider = PaidDataProvider(self.db, icp_id, 'trade_vendor', FakeTradeAdapter(),
                                    approval_id=approval_id)
        items = provider.search('PU belt', {'countries': ['Germany']}, 5)
        self.assertEqual(items[0]['name'], 'Trade GmbH')
        usage = self.db.execute('SELECT provider,amount,currency FROM call_usage').fetchone()
        self.assertEqual(tuple(usage), ('trade_vendor', 1.25, 'USD'))

    def test_missing_authorization_blocks_adapter_call(self):
        icp_id = self.icp()
        provider = PaidDataProvider(self.db, icp_id, 'trade_vendor', FakeTradeAdapter(),
                                    approval_id=None)
        with self.assertRaises(ValueError):
            provider.search('PU belt', {}, 5)
        self.assertEqual(self.db.execute('SELECT count(*) FROM call_usage').fetchone()[0], 0)

    def test_budget_overrun_rejects_results_and_records_known_charge(self):
        icp_id = self.icp()
        approval_id = authorize_paid_discovery(self.db, icp_id, 'trade_vendor', 1.0, 'Human')
        provider = PaidDataProvider(self.db, icp_id, 'trade_vendor', FakeTradeAdapter(),
                                    approval_id=approval_id)
        with self.assertRaises(ValueError):
            provider.search('PU belt', {}, 5)
        self.assertEqual(self.db.execute('SELECT amount FROM call_usage').fetchone()[0], 1.25)

    def test_different_adapter_can_be_substituted(self):
        class CompanyAdapter:
            def search(self, query, filters, limit):
                return {'items': [{'name': 'Data AG', 'source_type': 'paid_data',
                    'source_url': 'https://vendor.example.org/data-ag',
                    'discovery_reason': 'Company database record'}],
                    'amount': 0.75, 'currency': 'USD'}

        icp_id = self.icp()
        approval_id = authorize_paid_discovery(self.db, icp_id, 'company_vendor', 2.0, 'Human')
        provider = PaidDataProvider(self.db, icp_id, 'company_vendor', CompanyAdapter(),
                                    approval_id=approval_id)
        self.assertEqual(provider.search('PU belt', {}, 5)[0]['name'], 'Data AG')
        self.assertEqual(self.db.execute('SELECT amount FROM call_usage').fetchone()[0], 0.75)

    def test_unknown_cost_is_recorded_but_results_are_withheld(self):
        class UnknownCostAdapter:
            def search(self, query, filters, limit):
                return {'items': [], 'amount': None, 'currency': 'USD'}

        icp_id = self.icp()
        approval_id = authorize_paid_discovery(self.db, icp_id, 'unknown_vendor', 2.0, 'Human')
        provider = PaidDataProvider(self.db, icp_id, 'unknown_vendor', UnknownCostAdapter(),
                                    approval_id=approval_id)
        with self.assertRaises(ValueError):
            provider.search('PU belt', {}, 5)
        self.assertIsNone(self.db.execute('SELECT amount FROM call_usage').fetchone()[0])
        with self.assertRaises(ValueError):
            provider.search('PU belt', {}, 5)
        self.assertEqual(self.db.execute('SELECT count(*) FROM call_usage').fetchone()[0], 1)


if __name__ == '__main__':
    unittest.main()
