"""Separate explicit ICP fit from strength of supporting evidence."""

import json
from pathlib import Path
from urllib.parse import urlsplit

from services.core import row
from services.evidence_service import freshness_of


DEFAULT_WEIGHTS = {
    'product_business_match': 25,
    'company_type_match': 20,
    'application_match': 20,
    'demand_signal': 15,
    'procurement_role': 10,
}
DEFAULT_RULES_PATH = Path(__file__).resolve().parents[1] / 'config' / 'scoring_rules.json'


def load_rules(path=None):
    with open(path or DEFAULT_RULES_PATH, encoding='utf-8') as source:
        rules = json.load(source)
    weights = rules.get('weights')
    if not isinstance(rules.get('version'), str) or not rules['version'].strip():
        raise ValueError('评分规则 version 必须是非空字符串')
    if not isinstance(weights, dict) or set(weights) != set(DEFAULT_WEIGHTS) or any(
            type(weight) is not int or weight < 0 for weight in weights.values()) or not sum(weights.values()):
        raise ValueError('评分规则 weights 必须覆盖所有维度且总和大于零')
    for key in ('min_match_score', 'min_evidence_confidence'):
        value = rules.get(key)
        if type(value) is not int or not 0 <= value <= 100:
            raise ValueError(f'评分规则 {key} 必须在 0 到 100 之间')
    max_age = rules.get('max_evidence_age_days', 365)
    if type(max_age) is not int or max_age < 0:
        raise ValueError('评分规则 max_evidence_age_days 必须是非负整数')
    rules['max_evidence_age_days'] = max_age
    required = rules.get('required_dimensions')
    if not isinstance(required, list) or any(
            not isinstance(key, str) or key not in weights for key in required) or len(required) != len(set(required)):
        raise ValueError('评分规则 required_dimensions 无效')
    return rules


def calculate_scores(db, company_id: int, rules_path=None, *, as_of=None) -> dict:
    rules = load_rules(rules_path)
    weights = rules['weights']
    company = row(db, 'SELECT icp_id FROM companies WHERE id=?', (company_id,))
    icp = json.loads(row(db, 'SELECT data FROM icp_profiles WHERE id=?',
                         (company['icp_id'],))['data'])
    evidence = [dict(item) for item in db.execute('''SELECT * FROM evidence_records
        WHERE company_id=? AND source_type<>'discovery' ORDER BY id''', (company_id,))]
    verified = [item for item in evidence if item['status'] == 'observed'
                and item['verification'] == 'verified']
    negatives = [item for item in evidence if item['status'] == 'contradicted'
                 and item['verification'] == 'verified']
    linked = {item['id']: [(link['criterion_key'], link['criterion_value'])
        for link in db.execute('''SELECT criterion_key,criterion_value FROM evidence_icp_criteria
            WHERE evidence_id=? AND icp_id=?''', (item['id'], company['icp_id']))]
        for item in verified}
    negative_links = {item['id']: [(link['criterion_key'], link['criterion_value'])
        for link in db.execute('''SELECT criterion_key,criterion_value FROM evidence_icp_criteria
            WHERE evidence_id=? AND icp_id=?''', (item['id'], company['icp_id']))]
        for item in negatives}

    def match(key, values):
        accepted = {str(value).casefold() for value in values if value}
        return [item['id'] for item in verified if any(
            criterion == key and value.casefold() in accepted
            for criterion, value in linked[item['id']])]

    dimensions = {
        'product_business_match': match('product', [icp.get('product')]),
        'company_type_match': match('company_types', icp.get('company_types',
                                                             ['manufacturer'])),
        'application_match': match('application', [icp.get('application')]),
        'demand_signal': [item['id'] for item in verified if item['evidence_category']
                          in ('procurement', 'equipment', 'hiring')],
        'procurement_role': match('roles', icp.get('roles', [])),
    }
    negative_dimensions = {
        'product_business_match': ('product', [icp.get('product')]),
        'company_type_match': ('company_types', icp.get('company_types',
                                                       ['manufacturer'])),
        'application_match': ('application', [icp.get('application')]),
        'demand_signal': ('demand_signal', []),
        'procurement_role': ('roles', icp.get('roles', [])),
    }
    contradicted = {}
    for dimension, (key, values) in negative_dimensions.items():
        accepted = {str(value).casefold() for value in values if value}
        contradicted[dimension] = [item['id'] for item in negatives if any(
            criterion == key and value.casefold() in accepted
            for criterion, value in negative_links[item['id']])]
    fit = round(100 * sum(weight for key, weight in weights.items()
                          if dimensions[key] and not contradicted[key]) / sum(weights.values()))
    freshness = []
    host_points = {}
    for item in verified + negatives:
        state = freshness_of(item, as_of=as_of,
                             max_age_days=rules['max_evidence_age_days'])
        points = 20 if state['freshness_status'] == 'stale' else 50
        host = urlsplit(item['source_url']).hostname
        host_points[host] = max(host_points.get(host, 0), points)
        freshness.append({'evidence_id': item['id'],
                          'status': state['freshness_status'],
                          'age_days': state['evidence_age_days']})
    confidence = min(100, sum(host_points.values()))
    required_unknown = [key for key in rules['required_dimensions']
                        if not dimensions[key] and not contradicted[key]]
    required_contradicted = [key for key in rules['required_dimensions']
                            if contradicted[key]]
    match_met = fit >= rules['min_match_score']
    confidence_met = confidence >= rules['min_evidence_confidence']
    if negatives or required_contradicted:
        recommendation = {'status': 'unqualified',
            'reasons': ['已核验负面证据或必要条件与目标客户画像矛盾'],
            'evidence_ids': [item['id'] for item in negatives]}
    elif required_unknown or not match_met or not confidence_met:
        reasons = []
        if required_unknown:
            reasons.append('必要条件尚未核实：' + ', '.join(required_unknown))
        if not match_met:
            reasons.append('匹配度低于规则阈值，需补充对应业务证据')
        if not confidence_met:
            reasons.append('已核验证据的来源或时效不足')
        recommendation = {'status': 'pending_verification',
            'reasons': reasons, 'evidence_ids': [item['id'] for item in verified]}
    else:
        recommendation = {'status': 'qualified',
            'reasons': ['匹配度、证据置信度和必要条件均达到规则要求；仍需人工确认资格'],
            'evidence_ids': [item['id'] for item in verified]}
    return {'icp_match_score': fit, 'evidence_confidence': confidence,
            'qualification_recommendation': recommendation,
            'dimensions': {key: {'weight': weight,
                'status': 'contradicted' if contradicted[key] else
                          'supported' if dimensions[key] else 'unknown',
                'evidence_ids': dimensions[key],
                'negative_evidence_ids': contradicted[key]}
                for key, weight in weights.items()},
            'negative_evidence_ids': [item['id'] for item in negatives],
            'evidence_freshness': freshness,
            'rule_evaluation': {'version': rules['version'],
                'match_threshold_met': match_met,
                'confidence_threshold_met': confidence_met,
                'required_unknown': required_unknown,
                'required_contradicted': required_contradicted}}
