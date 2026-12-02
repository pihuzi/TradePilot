"""Build bounded, sourced context from approved database fields."""

from hashlib import sha256
import json
import re
from uuid import uuid4

from task_runtime import current_task_id, now


VERSION = '1'
OPERATION_BUDGETS = {'prospect_relevance': 6000, 'company_type': 6000,
                     'product_match': 8000, 'evidence_support': 8000,
                     'purchase_signal': 8000}


def company_context(db, company_id, operation, *, max_chars=None, evidence_ids=None):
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
        for field in ('claim', 'excerpt'):
            item[field] = re.sub(r'\b[^\s@]+@[^\s@]+\.[^\s@]+\b',
                                 '[redacted-email]', item[field])
        evidence.append(item)
    state = {'company_name': company['name'], 'country': company['country'],
             'industry': company['industry'], 'website': company['website'],
             'target_product': profile['product'], 'target_application': profile['application'],
             'target_industries': profile['industries'], 'target_countries': profile['countries'],
             'evidence': evidence}
    serialized = json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    budget = OPERATION_BUDGETS[operation] if max_chars is None else max_chars
    if type(budget) is not int or budget < 1 or len(serialized) > budget:
        raise ValueError('上下文超过预算；请缩小证据范围或人工复核')
    digest = sha256(serialized.encode('utf-8')).hexdigest()
    previous = db.execute('''SELECT context_refs_json FROM context_snapshots
        WHERE company_id=? AND operation=? ORDER BY created_at DESC,rowid DESC LIMIT 1''',
        (company_id, operation)).fetchone()
    refs = [item['id'] for item in evidence]
    old_refs = set(json.loads(previous['context_refs_json'])['evidence_ids']) if previous else set()
    with db:
        db.execute('''INSERT INTO context_snapshots(id,task_id,company_id,operation,
            context_version,context_hash,context_refs_json,token_estimate,created_at)
            VALUES(?,?,?,?,?,?,?,?,?)''',
            (str(uuid4()), current_task_id(), company_id, operation, VERSION, digest,
             json.dumps({'icp_id': company['icp_id'], 'icp_version': icp['version'],
                         'evidence_ids': refs}, separators=(',', ':')),
             (len(serialized) + 3) // 4, now()))
    return {'company_id': company_id, 'operation': operation, 'state': state,
            'evidence_refs': refs, 'new_evidence_refs': [ref for ref in refs if ref not in old_refs],
            'context_hash': digest, 'context_version': VERSION,
            'token_estimate': (len(serialized) + 3) // 4,
            'field_sources': {'company_name': 'companies.name', 'country': 'companies.country',
                'industry': 'companies.industry', 'website': 'companies.website',
                'target_product': 'icp_profiles.data.product',
                'target_application': 'icp_profiles.data.application',
                'target_industries': 'icp_profiles.data.industries',
                'target_countries': 'icp_profiles.data.countries',
                'evidence': 'verified evidence_records'}}
