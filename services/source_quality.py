"""Transparent provenance hints and actual candidate conversion by source."""

from domain.company_identity import normalize_domain

WEIGHTS = {
    'company_domain_match': 1.0,
    'curated_directory': 0.8,
    'directory': 0.55,
    'paid_data': 0.5,
    'signal': 0.4,
    'aggregator': 0.25,
    'other': 0.1,
}


def _tier(provider, source_type, source_url, website):
    if website:
        try:
            if normalize_domain(source_url) == normalize_domain(website):
                return 'company_domain_match'
        except ValueError:
            pass
    if provider in ('association_import', 'exhibition_import'):
        return 'curated_directory'
    if source_type == 'directory':
        return 'directory'
    if source_type == 'paid_data':
        return 'paid_data'
    if source_type == 'signal':
        return 'signal'
    if source_type == 'search':
        return 'aggregator'
    return 'other'


def source_quality(db, icp_id=None):
    """Group source hints and actual yield; never convert a hint to fact."""
    if icp_id is not None and db.execute('SELECT 1 FROM icp_profiles WHERE id=?',
                                          (icp_id,)).fetchone() is None:
        raise ValueError('ICP 不存在')
    rows = db.execute('''SELECT s.candidate_id,s.provider,s.source_type,s.source_url,
        p.website,p.promoted_company_id,c.status AS company_status
        FROM candidate_sources s JOIN prospect_candidates p ON p.id=s.candidate_id
        LEFT JOIN companies c ON c.id=p.promoted_company_id
        WHERE ? IS NULL OR p.icp_id=?''', (icp_id, icp_id)).fetchall()
    grouped = {}
    for row in rows:
        tier = _tier(row['provider'], row['source_type'], row['source_url'], row['website'])
        key = (row['provider'], row['source_type'], tier)
        group = grouped.setdefault(key, {'candidates': set(), 'promoted': set(),
                                         'qualified': set()})
        group['candidates'].add(row['candidate_id'])
        if row['promoted_company_id'] is not None:
            group['promoted'].add(row['candidate_id'])
        if row['company_status'] == 'qualified':
            group['qualified'].add(row['candidate_id'])
    result = []
    for (provider, source_type, tier), group in sorted(grouped.items()):
        count = len(group['candidates'])
        qualified = len(group['qualified'])
        result.append({'provider': provider, 'source_type': source_type,
            'quality_tier': tier, 'source_weight': WEIGHTS[tier],
            'candidates': count, 'promoted': len(group['promoted']),
            'qualified': qualified, 'qualified_rate': round(qualified / count, 4)})
    return result


def provider_effectiveness(db, icp_id=None, *, min_sample=5, low_rate=0.1):
    if icp_id is not None and db.execute('SELECT 1 FROM icp_profiles WHERE id=?',
                                          (icp_id,)).fetchone() is None:
        raise ValueError('ICP 不存在')
    rows = db.execute('''SELECT DISTINCT s.provider,s.candidate_id,
        p.promoted_company_id,c.status AS company_status,
        CASE WHEN EXISTS(SELECT 1 FROM evidence_records e
            WHERE e.company_id=c.id AND e.source_type<>'discovery'
              AND e.verification='verified') THEN 1 ELSE 0 END AS researched
        FROM candidate_sources s JOIN prospect_candidates p ON p.id=s.candidate_id
        LEFT JOIN companies c ON c.id=p.promoted_company_id
        WHERE ? IS NULL OR p.icp_id=?''', (icp_id, icp_id)).fetchall()
    groups = {}
    for item in rows:
        group = groups.setdefault(item['provider'], {'candidates': set(),
            'promoted': set(), 'researched': set(), 'qualified': set()})
        candidate_id = item['candidate_id']
        group['candidates'].add(candidate_id)
        if item['promoted_company_id'] is not None:
            group['promoted'].add(candidate_id)
        if item['researched']:
            group['researched'].add(candidate_id)
        if item['company_status'] == 'qualified':
            group['qualified'].add(candidate_id)
    result = []
    for provider, group in sorted(groups.items()):
        total = len(group['candidates'])
        rate = round(len(group['qualified']) / total, 4)
        enough = total >= min_sample
        result.append({'provider': provider, 'candidates': total,
            'promoted': len(group['promoted']), 'researched': len(group['researched']),
            'qualified': len(group['qualified']), 'qualified_rate': rate,
            'low_quality_flag': enough and rate < low_rate,
            'assessment': ('sample_insufficient' if not enough else
                           'low_qualified_yield' if rate < low_rate else 'measured')})
    return result
