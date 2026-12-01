"""Read-only, evidence-linked company research report."""

import json

from services.core import row
from services.evidence_service import evidence_record
from services.scoring import calculate_scores
from services.sales_state import company_sales_states

PROFILE_FIELDS = ('products', 'services', 'processes', 'equipment', 'industries')


def research_report(db, company_id: int, rules_path=None) -> dict:
    company = row(db, 'SELECT * FROM companies WHERE id=?', (company_id,))
    icp_row = row(db, 'SELECT id,version,status,data FROM icp_profiles WHERE id=?',
                  (company['icp_id'],))
    icp = {'icp_id': icp_row['id'], 'version': icp_row['version'],
           'status': icp_row['status'], **json.loads(icp_row['data'])}
    evidence = [evidence_record(item, db) for item in db.execute(
        'SELECT * FROM evidence_records WHERE company_id=? ORDER BY id', (company_id,))]
    profile = {field: [] for field in PROFILE_FIELDS}
    for item in evidence:
        claim = item['claim']
        for field in PROFILE_FIELDS:
            prefix = f'官网列示 {field} 条目：'
            if claim.startswith(prefix):
                profile[field].append({'value': claim[len(prefix):],
                    'evidence_id': item['evidence_id'],
                    'source_url': item['source_url'],
                    'verification_status': item['verification_status']})
                break
    profile['country'] = ({'value': company['country'],
                           'source': 'company_record', 'status': 'unverified'}
                          if company['country'] else None)
    qualification = db.execute('''SELECT score,rationale,decision,reviewer,created_at
        FROM qualification_records WHERE company_id=? ORDER BY id DESC LIMIT 1''',
        (company_id,)).fetchone()
    criteria = [dict(item) for item in db.execute('''SELECT e.evidence_id,
        c.criterion_key,c.criterion_value FROM evidence_icp_criteria c
        JOIN (SELECT id AS evidence_id FROM evidence_records WHERE company_id=?) e
        ON e.evidence_id=c.evidence_id WHERE c.icp_id=? ORDER BY c.id''',
        (company_id, company['icp_id']))]
    risks = [{'evidence_id': item['evidence_id'], 'claim': item['claim'],
              'source_url': item['source_url'],
              'verification_status': item['verification_status']}
             for item in evidence if item['status'] == 'contradicted']
    unknowns = [f'缺少 {field} 的明确官网条目' for field in PROFILE_FIELDS
                if not profile[field]]
    if not any(item['source_type'] != 'discovery' and
               item['verification_status'] == 'verified' for item in evidence):
        unknowns.append('尚无人工核验的业务证据')
    if qualification is None:
        unknowns.append('尚未执行资格评估')
    next_step = ('保留人工拒绝记录；如需重审请人工处理' if company['status'] == 'rejected' else
                 '可准备人工审查的触达草稿' if company['status'] == 'qualified' else
                 '人工审核资格' if company['status'] == 'pending_review' else
                 '补充并人工核验业务证据')
    return {'company': {'company_id': company['id'], 'name': company['name'],
                        'domain': company['domain'], 'country': company['country'],
                        'industry': company['industry'], 'status': company['status']},
            'icp': icp, 'profile': profile,
            'icp_match': {'icp_id': company['icp_id'], 'condition_evidence': criteria},
            'qualification': dict(qualification) if qualification else None,
            'scoring': calculate_scores(db, company_id, rules_path),
            'sales': company_sales_states(db, company_id),
            'evidence': evidence, 'risks': risks, 'unknowns': unknowns,
            'next_step': next_step}
