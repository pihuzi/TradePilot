"""Build bounded incremental company context from verified, sourced evidence."""

from hashlib import sha256
import json
import re
from uuid import uuid4

from task_runtime import current_task_id, now


VERSION = '2'
OPERATION_BUDGETS = {'prospect_relevance': 6000, 'company_type': 6000,
                     'product_match': 8000, 'evidence_support': 8000,
                     'purchase_signal': 8000}
EMAIL = re.compile(r'\b[^\s@]+@[^\s@]+\.[^\s@]+\b')


def _serialized(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                      allow_nan=False)


def _hash(value):
    return sha256(_serialized(value).encode('utf-8')).hexdigest()


def persist_company_context(db, context):
    """Advance the context cursor only after the caller accepts the model result."""
    with db:
        db.execute('''INSERT INTO context_snapshots(id,task_id,company_id,operation,
            context_version,context_hash,context_refs_json,token_estimate,created_at)
            VALUES(?,?,?,?,?,?,?,?,?)''',
            (str(uuid4()), current_task_id(), context['company_id'], context['operation'],
             VERSION, context['context_hash'], _serialized(context['snapshot_refs']),
             context['token_estimate'], now()))


def company_context(db, company_id, operation, *, max_chars=None, evidence_ids=None,
                    template_version=None, rule_version=None, persist=False):
    if operation not in OPERATION_BUDGETS:
        raise ValueError('不支持的上下文操作')
    company = db.execute('''SELECT id,icp_id,name,country,industry,website FROM companies
        WHERE id=?''', (company_id,)).fetchone()
    if company is None:
        raise ValueError('企业不存在')
    icp = db.execute('SELECT data,version FROM icp_profiles WHERE id=?',
                     (company['icp_id'],)).fetchone()
    profile = json.loads(icp['data'])
    rows = db.execute('''SELECT id,claim,excerpt,source_url,published_at,collected_at,
        evidence_category,status FROM evidence_records
        WHERE company_id=? AND verification='verified' AND source_type<>'discovery'
        ORDER BY id''', (company_id,)).fetchall()
    if evidence_ids is not None:
        allowed = set(evidence_ids)
        if not allowed or any(type(value) is not int for value in allowed):
            raise ValueError('evidence_ids 必须是非空整数数组')
        if not allowed <= {row['id'] for row in rows}:
            raise ValueError('证据不存在或尚未核验')
        rows = [row for row in rows if row['id'] in allowed]
    evidence = []
    for row in rows:
        item = dict(row)
        for field in ('claim', 'excerpt', 'source_url'):
            item[field] = EMAIL.sub('[redacted-email]', item[field])
        evidence.append(item)
    base = {'company_name': company['name'], 'country': company['country'],
            'industry': company['industry'], 'website': company['website'],
            'target_product': profile['product'], 'target_application': profile['application'],
            'target_industries': profile['industries'], 'target_countries': profile['countries']}
    base_hash = _hash({'base': base, 'icp_version': icp['version']})
    fingerprints = {str(item['id']): _hash(item) for item in evidence}
    full_hash = _hash({'base_hash': base_hash, 'evidence': evidence})
    previous = db.execute('''SELECT context_version,context_refs_json FROM context_snapshots
        WHERE company_id=? AND operation=? ORDER BY created_at DESC,rowid DESC LIMIT 1''',
        (company_id, operation)).fetchone()
    old = json.loads(previous['context_refs_json']) if previous else {}
    reusable = (previous is not None and previous['context_version'] == VERSION and
                old.get('base_hash') == base_hash and
                old.get('template_version') == template_version and
                old.get('rule_version') == rule_version)
    old_fingerprints = old.get('evidence_fingerprints', {}) if reusable else {}
    old_summary = {str(item['id']): item for item in old.get('historical_summary', [])}
    historical, new = [], []
    for item in evidence:
        key = str(item['id'])
        if old_fingerprints.get(key) == fingerprints[key] and key in old_summary:
            historical.append(old_summary[key])
        else:
            new.append(item)
    summary = [{'id': item['id'], 'claim': item['claim'],
                'source_url': item['source_url'], 'published_at': item['published_at'],
                'collected_at': item['collected_at'], 'status': item['status']}
               for item in evidence]
    state = {**base, 'historical_evidence': historical, 'evidence': new}
    serialized = _serialized(state)
    budget = OPERATION_BUDGETS[operation] if max_chars is None else max_chars
    if type(budget) is not int or budget < 1 or len(serialized) > budget:
        raise ValueError('上下文超过预算；请缩小证据范围或人工复核')
    refs = [item['id'] for item in evidence]
    context = {'company_id': company_id, 'operation': operation, 'state': state,
        'evidence_refs': refs, 'new_evidence_refs': [item['id'] for item in new],
        'context_hash': full_hash, 'context_version': VERSION,
        'token_estimate': (len(serialized) + 3) // 4,
        'token_estimate_kind': 'character_heuristic',
        'snapshot_refs': {'icp_id': company['icp_id'], 'icp_version': icp['version'],
            'template_version': template_version, 'rule_version': rule_version,
            'base_hash': base_hash, 'evidence_ids': refs,
            'evidence_fingerprints': fingerprints, 'historical_summary': summary},
        'field_sources': {'company_name': 'companies.name', 'country': 'companies.country',
            'industry': 'companies.industry', 'website': 'companies.website',
            'target_product': 'icp_profiles.data.product',
            'target_application': 'icp_profiles.data.application',
            'target_industries': 'icp_profiles.data.industries',
            'target_countries': 'icp_profiles.data.countries',
            'evidence': 'verified evidence_records',
            'historical_evidence': 'versioned context_snapshots.context_refs_json'}}
    if persist:
        persist_company_context(db, context)
    return context
