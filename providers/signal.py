"""Import sourced public business signals as unverified research leads."""

from datetime import datetime

from domain.common import url
from domain.company_identity import normalize_name
from providers.discovery_contract import DiscoveryProvider, DiscoveryProviderError

SIGNAL_TYPES = frozenset({'hiring', 'expansion', 'procurement_notice', 'product_change'})


class SignalProvider(DiscoveryProvider):
    name = 'signal_import'
    source_type = 'signal'

    def __init__(self, items):
        self.items = items

    def search(self, query, filters, limit):
        if not isinstance(self.items, list):
            raise DiscoveryProviderError('INVALID_INPUT', 'Signal items must be an array')
        results = []
        for item in self.items:
            if not isinstance(item, dict):
                raise DiscoveryProviderError('INVALID_RESULT', 'Signal item must be an object')
            try:
                name = normalize_name(item.get('name'))
                source = url(item.get('source_url'))
                kind = item.get('signal_type')
                if not isinstance(kind, str) or kind not in SIGNAL_TYPES:
                    raise ValueError('Unsupported signal_type')
                claim = item.get('signal_text')
                if not isinstance(claim, str) or not claim.strip() or len(claim) > 5000:
                    raise ValueError('signal_text must be nonempty and at most 5000 characters')
                observed = item.get('observed_at')
                if not isinstance(observed, str) or datetime.fromisoformat(
                        observed.replace('Z', '+00:00')).tzinfo is None:
                    raise ValueError('observed_at must include timezone')
            except (ValueError, TypeError) as exc:
                raise DiscoveryProviderError('INVALID_RESULT', f'Signal record: {exc}') from exc
            results.append({**item, 'name': name, 'source_url': source,
                'source_type': self.source_type,
                'discovery_reason': f'{kind}: {claim.strip()} (research lead; purchase intent unverified)'})
            if len(results) >= limit:
                break
        return results
