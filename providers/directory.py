"""Validate and filter imported company directory records."""

from domain.common import url
from domain.company_identity import normalize_country, normalize_name
from domain.candidate_identity import country_key
from providers.discovery_contract import DiscoveryProvider, DiscoveryProviderError


KINDS = frozenset({'directory', 'association', 'exhibition'})


class DirectoryProvider(DiscoveryProvider):
    source_type = 'directory'

    def __init__(self, items, directory_kind='directory'):
        if not isinstance(directory_kind, str) or directory_kind not in KINDS:
            raise DiscoveryProviderError('INVALID_PROVIDER',
                                         f'Unknown directory kind: {directory_kind}')
        self.items = items
        self.directory_kind = directory_kind
        self.name = f'{directory_kind}_import'

    def search(self, query, filters, limit):
        if not isinstance(self.items, list):
            raise DiscoveryProviderError('INVALID_INPUT', 'Directory items must be an array')
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise DiscoveryProviderError('INVALID_INPUT', 'Directory limit must be positive')
        countries = {country_key(value) for value in filters.get('countries', [])}
        industries = {value.casefold() for value in filters.get('industries', [])}
        results = []
        for item in self.items:
            if not isinstance(item, dict):
                raise DiscoveryProviderError('INVALID_RESULT', 'Directory item must be an object')
            try:
                name = normalize_name(item.get('name'))
                source = url(item.get('source_url'))
                if item.get('website'):
                    url(item['website'])
                reason = item.get('discovery_reason')
                if not isinstance(reason, str) or not reason.strip():
                    raise ValueError('discovery_reason is required')
                country = normalize_country(item.get('country'))
                industry = item.get('industry')
                if industry is not None and not isinstance(industry, str):
                    raise ValueError('industry must be text')
            except ValueError as exc:
                raise DiscoveryProviderError('INVALID_RESULT', f'Directory record: {exc}') from exc
            if country and countries and country_key(country) not in countries:
                continue
            if industry and industries and industry.casefold() not in industries:
                continue
            results.append({**item, 'name': name, 'source_url': source,
                            'country': country, 'source_type': self.source_type})
            if len(results) >= limit:
                break
        return results
