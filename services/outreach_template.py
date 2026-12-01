"""Draft outreach from reviewed facts without inferring customer demand."""

import json

from services.core import draft, row


def generate_outreach_draft(db, company_id, contact_id, evidence_ids):
    if (not isinstance(evidence_ids, list) or not 1 <= len(evidence_ids) <= 3
            or any(type(identifier) is not int for identifier in evidence_ids)
            or len(set(evidence_ids)) != len(evidence_ids)):
        raise ValueError('请提供 1 至 3 个不同的证据 ID')
    company = row(db, 'SELECT * FROM companies WHERE id=?', (company_id,))
    person = row(db, 'SELECT * FROM contacts WHERE id=? AND company_id=?',
                 (contact_id, company_id))
    icp = json.loads(row(db, 'SELECT data FROM icp_profiles WHERE id=?',
                         (company['icp_id'],))['data'])
    placeholders = ','.join('?' for _ in evidence_ids)
    evidence = db.execute(f'''SELECT id,excerpt,source_url FROM evidence_records
        WHERE company_id=? AND id IN ({placeholders}) AND status='observed'
        AND verification='verified' AND source_type<>'discovery' ORDER BY id''',
        (company_id, *evidence_ids)).fetchall()
    if len(evidence) != len(evidence_ids):
        raise ValueError('邮件仅能引用该企业已人工核验的业务证据')
    subject = f"{icp['product']} | {company['name']}"
    greeting = f"Hello {person['name'].strip()}," if person['name'] and person['name'].strip() else 'Hello,'
    quoted = '\n'.join(f"- “{' '.join(item['excerpt'].split())[:240]}” ({item['source_url']})"
                       for item in evidence)
    body = (f"{greeting}\n\nI am contacting you about {icp['product']}. "
            f"I reviewed the following public information about {company['name']}:\n"
            f"{quoted}\n\nWould it be useful to discuss whether our product is relevant "
            f"to your work?\n\nBest regards")
    result = draft(db, company_id, contact_id, subject, body)
    return {**result, 'subject': subject, 'body': body,
            'evidence_ids': [item['id'] for item in evidence]}
