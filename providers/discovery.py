"""Provider-backed candidate discovery with conservative identity merging."""

import json
import xml.etree.ElementTree as ET

from domain.common import url
from domain.company_identity import normalize_country, normalize_domain, normalize_name
from domain.candidate_identity import normalize_candidate
from providers.discovery_contract import (DiscoveryProvider, DiscoveryProviderError,
                                          create_provider, register_provider, validate_result)
from providers.directory import DirectoryProvider
from providers.web import search_rss
from providers.search import build_search_queries
from providers.signal import SignalProvider
from services.core import row
from services.candidate_dedupe import resolve_candidate
from services.discovery_runs import begin_discovery_run, finish_discovery_run
from task_runtime import now


class SearchResultProvider(DirectoryProvider):
    source_type = 'search'

    def __init__(self, items):
        super().__init__(items)
        self.name = 'search_results'


class BingSearchProvider(DiscoveryProvider):
    name = 'bing_rss'
    source_type = 'search'

    def search(self, query, filters, limit):
        results = []
        queries = filters.get('queries', [query])
        for terms in queries:
            try:
                root = ET.fromstring(search_rss(terms))
            except ET.ParseError as exc:
                raise DiscoveryProviderError('PROVIDER_FAILURE', 'Bing RSS returned invalid XML') from exc
            for item in root.findall('.//item'):
                name, link = item.findtext('title'), item.findtext('link')
                if name and link:
                    excerpt = item.findtext('description') or name
                    results.append({'name': name, 'source_type': self.source_type,
                                    'source_url': link,
                                    'discovery_reason': f'{terms}: {excerpt}'})
                if len(results) >= limit:
                    break
            if len(results) >= limit:
                break
        return results


def discovery_strategy(db, icp_id: int) -> dict:
    icp = row(db, 'SELECT status,data FROM icp_profiles WHERE id=?', (icp_id,))
    if icp['status'] != 'approved':
        raise ValueError('ICP 必须先由人工审批')
    data = json.loads(icp['data'])
    queries = build_search_queries(data)
    return {'query': queries[0], 'queries': queries,
            'countries': data['countries'], 'industries': data['industries'],
            'company_types': data.get('company_types', ['manufacturer']),
            'roles': data['roles']}


def discover_from_providers(db, icp_id: int, providers: list[DiscoveryProvider], limit=20) -> dict:
    strategy = discovery_strategy(db, icp_id)
    if not isinstance(limit, int) or not 1 <= limit <= 50:
        raise ValueError('limit 必须在 1 至 50 之间')
    if any(not isinstance(provider, DiscoveryProvider) for provider in providers):
        raise DiscoveryProviderError('INVALID_PROVIDER', 'Invalid discovery provider')
    run_id = begin_discovery_run(db, icp_id, strategy, providers)
    candidates = {}
    findings = []
    try:
        for provider in providers:
            try:
                items = provider.search(strategy['query'], strategy, limit)
            except DiscoveryProviderError:
                raise
            except (OSError, ValueError, ET.ParseError) as exc:
                raise DiscoveryProviderError('PROVIDER_FAILURE',
                                             f'{provider.name}: {exc}') from exc
            if not isinstance(items, list):
                raise DiscoveryProviderError('INVALID_RESULT', 'Provider search must return an array')
            for item in items[:limit]:
                validate_result(provider, item)
                findings.append((provider, item))
        for provider, item in findings:
            candidate = normalize_candidate(item)
            name = candidate['name']
            source_url = candidate['source_url']
            reason = candidate['discovery_reason']
            identifier = resolve_candidate(db, icp_id, candidate)
            with db:
                db.execute('''INSERT OR IGNORE INTO candidate_sources
                    (candidate_id,provider,source_type,source_url,discovery_reason,discovered_at)
                    VALUES(?,?,?,?,?,?)''', (identifier, provider.name, provider.source_type,
                                             source_url, reason, now()))
                if provider.source_type == 'signal':
                    db.execute('''INSERT OR IGNORE INTO candidate_signals
                        (candidate_id,signal_type,signal_text,source_url,observed_at,recorded_at)
                        VALUES(?,?,?,?,?,?)''', (identifier, item['signal_type'], item['signal_text'],
                                                  source_url, item['observed_at'], now()))
            candidates[identifier] = {'candidate_id': identifier, 'name': name,
                                      'domain': candidate['domain']}
        saved_findings = [{key: item.get(key) for key in (
            'name', 'website', 'country', 'industry', 'source_type', 'source_url',
            'discovery_reason', 'signal_type', 'observed_at') if item.get(key) is not None}
            | {'provider': provider.name} for provider, item in findings]
        finish_discovery_run(db, run_id, findings=saved_findings,
                             candidate_ids=list(candidates))
        return {'icp_id': icp_id, 'discovery_run_id': run_id,
                'strategy': strategy, 'candidates': list(candidates.values())}
    except Exception as exc:
        finish_discovery_run(db, run_id, error=exc)
        raise


register_provider('directory', lambda source: DirectoryProvider(
    source.get('items'), source.get('directory_kind', 'directory')))
register_provider('search_results', lambda source: SearchResultProvider(source.get('items')))
register_provider('bing_rss', lambda source: BingSearchProvider())
register_provider('signal', lambda source: SignalProvider(source.get('items')))
