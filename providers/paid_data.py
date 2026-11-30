"""Replaceable paid data adapter with scoped approval and actual cost audit."""

import math

from call_costs import record_usage
from providers.discovery_contract import DiscoveryProvider, DiscoveryProviderError, validate_result
from task_runtime import now


def authorize_paid_discovery(db, icp_id, provider, budget, reviewer):
    """Persist a human-approved ICP/provider budget; host authenticates reviewer."""
    icp = db.execute('SELECT status FROM icp_profiles WHERE id=?', (icp_id,)).fetchone()
    if icp is None or icp['status'] != 'approved':
        raise ValueError('Paid discovery requires approved ICP')
    if not isinstance(provider, str) or not provider.strip():
        raise ValueError('Provider name is required')
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError('Reviewer is required')
    if (not isinstance(budget, (int, float)) or isinstance(budget, bool)
            or not math.isfinite(budget) or budget < 0):
        raise ValueError('Budget must be a nonnegative finite amount')
    with db:
        return db.execute('''INSERT INTO paid_discovery_authorizations
            (icp_id,provider,budget,reviewer,created_at) VALUES(?,?,?,?,?)''',
            (icp_id, provider.strip(), budget, reviewer.strip(), now())).lastrowid


class PaidDataProvider(DiscoveryProvider):
    source_type = 'paid_data'

    def __init__(self, db, icp_id, name, adapter, *, approval_id):
        self.db = db
        self.icp_id = icp_id
        self.name = name
        self.adapter = adapter
        self.approval_id = approval_id

    def search(self, query, filters, limit):
        approval = self.db.execute('''SELECT icp_id,provider,budget,spent,currency
            FROM paid_discovery_authorizations WHERE id=?''', (self.approval_id,)).fetchone()
        if (approval is None or approval['icp_id'] != self.icp_id
                or approval['provider'] != self.name):
            raise DiscoveryProviderError('APPROVAL_REQUIRED',
                                         'Paid discovery requires matching approval')
        if approval['spent'] >= approval['budget']:
            raise DiscoveryProviderError('BUDGET_EXCEEDED', 'Paid discovery budget exhausted')
        if not hasattr(self.adapter, 'search'):
            raise DiscoveryProviderError('INVALID_PROVIDER', 'Paid adapter must implement search')
        try:
            response = self.adapter.search(query, filters, limit)
        except (OSError, ValueError) as exc:
            record_usage(self.db, provider=self.name, amount=None)
            raise DiscoveryProviderError('PROVIDER_FAILURE', f'{self.name}: {exc}') from exc
        if not isinstance(response, dict):
            raise DiscoveryProviderError('INVALID_RESULT', 'Paid adapter response must be an object')
        amount, currency = response.get('amount'), response.get('currency')
        record_usage(self.db, provider=self.name, amount=amount, currency=currency)
        if amount is None:
            with self.db:
                self.db.execute('UPDATE paid_discovery_authorizations SET spent=budget WHERE id=?',
                                (self.approval_id,))
            raise DiscoveryProviderError('COST_UNKNOWN', 'Paid provider cost is unknown; results withheld')
        with self.db:
            self.db.execute('UPDATE paid_discovery_authorizations SET spent=spent+? WHERE id=?',
                            (amount, self.approval_id))
        if currency != approval['currency']:
            raise DiscoveryProviderError('CURRENCY_MISMATCH', 'Paid provider charged another currency')
        if approval['spent'] + amount > approval['budget']:
            raise DiscoveryProviderError('BUDGET_EXCEEDED', 'Paid provider exceeded approved budget')
        items = response.get('items')
        if not isinstance(items, list):
            raise DiscoveryProviderError('INVALID_RESULT', 'Paid adapter items must be an array')
        for item in items[:limit]:
            validate_result(self, item)
        return items[:limit]
