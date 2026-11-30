"""Separate explicit ICP fit from strength of supporting evidence."""

import json
from urllib.parse import urlsplit

from services.core import row


DEFAULT_WEIGHTS = {
    'product_business_match': 25,
    'company_type_match': 20,
    'application_match': 20,
    'demand_signal': 15,
    'procurement_role': 10,
}


def calculate_scores(db, company_id: int) -> dict:
    company = row(db, 'SELECT icp_id FROM companies WHERE id=?', (company_id,))
    icp = json.loads(row(db, 'SELECT data FROM icp_profiles WHERE id=?',
                         (company['icp_id'],))['data'])
    evidence = [dict(item) for item in db.execute('''SELECT * FROM evidence_records
        WHERE company_id=? AND source_type<>'discovery' ORDER BY id''', (company_id,))]
    verified = [item for item in evidence if item['status'] == 'observed'
                and item['verification'] == 'verified']
    linked = {item['id']: [(link['criterion_key'], link['criterion_value'])
        for link in db.execute('''SELECT criterion_key,criterion_value FROM evidence_icp_criteria
            WHERE evidence_id=? AND icp_id=?''', (item['id'], company['icp_id']))]
        for item in verified}

    def match(key, values):
        accepted = {str(value).casefold() for value in values if value}
        return [item['id'] for item in verified if any(
            criterion == key and value.casefold() in accepted
            for criterion, value in linked[item['id']])]

    dimensions = {
        'product_business_match': match('product', [icp.get('product')]),
        'company_type_match': [],
        'application_match': match('application', [icp.get('application')]),
        'demand_signal': [item['id'] for item in verified if item['evidence_category']
                          in ('procurement', 'equipment', 'hiring')],
        'procurement_role': match('roles', icp.get('roles', [])),
    }
    fit = round(100 * sum(weight for key, weight in DEFAULT_WEIGHTS.items()
                          if dimensions[key]) / sum(DEFAULT_WEIGHTS.values()))
    hosts = {urlsplit(item['source_url']).hostname for item in verified}
    confidence = min(100, len(hosts) * 50)
    return {'icp_match_score': fit, 'evidence_confidence': confidence,
            'dimensions': {key: {'weight': weight,
                'status': 'supported' if dimensions[key] else 'unknown',
                'evidence_ids': dimensions[key]}
                for key, weight in DEFAULT_WEIGHTS.items()}}
