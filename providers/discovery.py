"""Provider-backed candidate discovery with conservative identity merging."""

import json
import xml.etree.ElementTree as ET

from domain.common import url
from domain.company_identity import normalize_country, normalize_domain, normalize_name
from providers.web import search_rss
from services.core import candidate_add, row
from task_runtime import now


class DiscoveryProvider:
    name = 'provider'
    source_type = 'other'

    def search(self, strategy: dict, limit: int) -> list[dict]:
        raise NotImplementedError


class DirectoryProvider(DiscoveryProvider):
    name = 'directory_import'
    source_type = 'directory'

    def __init__(self, items):
        self.items = items

    def search(self, strategy, limit):
        if not isinstance(self.items, list):
            raise ValueError('Directory items must be an array')
        return self.items[:limit]


class SearchResultProvider(DirectoryProvider):
    name = 'search_results'
    source_type = 'search'


class BingSearchProvider(DiscoveryProvider):
    name = 'bing_rss'
    source_type = 'search'

    def search(self, strategy, limit):
        root = ET.fromstring(search_rss(strategy['query']))
        results = []
        for item in root.findall('.//item'):
            name, link = item.findtext('title'), item.findtext('link')
            if name and link:
                results.append({'name': name, 'source_url': link,
                                'discovery_reason': item.findtext('description') or name})
            if len(results) >= limit:
                break
        return results


def discovery_strategy(db, icp_id: int) -> dict:
    icp = row(db, 'SELECT status,data FROM icp_profiles WHERE id=?', (icp_id,))
    if icp['status'] != 'approved':
        raise ValueError('ICP 必须先由人工审批')
    data = json.loads(icp['data'])
    terms = [data['product'], data['industries'][0], data['countries'][0]]
    return {'query': ' '.join(f'"{term}"' for term in terms) + ' manufacturer company',
            'countries': data['countries'], 'industries': data['industries'],
            'roles': data['roles']}


def _existing_candidate(db, icp_id, name, country, website):
    target_domain = normalize_domain(website) if website else None
    for candidate in db.execute('SELECT id,name,country,website FROM prospect_candidates WHERE icp_id=?',
                                (icp_id,)):
        if target_domain and candidate['website'] and normalize_domain(candidate['website']) == target_domain:
            return candidate['id']
        if (name.casefold() == candidate['name'].casefold() and country and candidate['country']
                and country.casefold() == candidate['country'].casefold()):
            return candidate['id']
    return None


def discover_from_providers(db, icp_id: int, providers: list[DiscoveryProvider], limit=20) -> dict:
    strategy = discovery_strategy(db, icp_id)
    if not isinstance(limit, int) or not 1 <= limit <= 50:
        raise ValueError('limit 必须在 1 至 50 之间')
    candidates = {}
    for provider in providers:
        if not isinstance(provider, DiscoveryProvider):
            raise ValueError('Invalid discovery provider')
        items = provider.search(strategy, limit)
        if not isinstance(items, list):
            raise ValueError('Provider search must return an array')
        for item in items[:limit]:
            name = normalize_name(item.get('name'))
            country = normalize_country(item.get('country'))
            website = url(item['website']) if item.get('website') else None
            source_url = url(item.get('source_url'))
            reason = item.get('discovery_reason')
            if not isinstance(reason, str) or not reason.strip():
                raise ValueError('discovery_reason is required')
            identifier = _existing_candidate(db, icp_id, name, country, website)
            if identifier is None:
                identifier = candidate_add(db, icp_id, {'name': name, 'country': country,
                    'website': website, 'source_url': source_url,
                    'source_excerpt': reason, 'industry': item.get('industry')})['candidate_id']
            with db:
                db.execute('''INSERT OR IGNORE INTO candidate_sources
                    (candidate_id,provider,source_type,source_url,discovery_reason,discovered_at)
                    VALUES(?,?,?,?,?,?)''', (identifier, provider.name, provider.source_type,
                                             source_url, reason.strip(), now()))
            candidates[identifier] = {'candidate_id': identifier, 'name': name,
                                      'domain': normalize_domain(website) if website else None}
    return {'icp_id': icp_id, 'strategy': strategy, 'candidates': list(candidates.values())}
