"""Aggregate recorded model usage while retaining unknown fields explicitly."""

import json


def _empty():
    return {'calls': 0, 'failed': 0, 'input_tokens': 0, 'output_tokens': 0,
            'cached_tokens': 0, 'unknown_token_calls': 0, 'known_cost': 0.0,
            'unknown_cost_calls': 0, 'latency_ms': 0}


def _record(item, row):
    item['calls'] += 1
    item['failed'] += row['status'] == 'failed'
    item['input_tokens'] += row['input_tokens'] or 0
    item['output_tokens'] += row['output_tokens'] or 0
    item['cached_tokens'] += row['cached_tokens'] or 0
    item['unknown_token_calls'] += (row['input_tokens'] is None or
                                    row['output_tokens'] is None)
    item['latency_ms'] += row['latency_ms'] or 0
    if row['estimated_cost'] is None:
        item['unknown_cost_calls'] += 1
    else:
        item['known_cost'] += row['estimated_cost']


def _finalize(item):
    item['known_cost'] = round(item['known_cost'], 6)
    item['total_cost'] = None if item['unknown_cost_calls'] else item['known_cost']
    return item


def _cache_observations(db, *, task_id=None, company_id=None, skill_name=None):
    rows = db.execute('''SELECT input_json,output_json FROM skill_runs
        WHERE status='completed' AND (? IS NULL OR task_id=?)
          AND (? IS NULL OR skill_name=?)
          AND skill_name IN ('01-market-icp','02-prospect-discovery',
              '04-outreach-followup','05-acquisition-intelligence')''',
        (task_id, task_id, skill_name, skill_name)).fetchall()
    observed = []
    for row in rows:
        try:
            operation = json.loads(row['input_json'])['data']['operation']
            data = json.loads(row['output_json'])['data']
        except (TypeError, ValueError, KeyError):
            continue
        if operation in ('jev-review-company', 'jev-review-reply',
                         'jev-review-icp', 'jev-review-feedback'):
            items = [data]
        elif operation == 'jev-review-batch':
            items = data.get('results', [])
        else:
            continue
        for item in items:
            if (isinstance(item, dict) and type(item.get('cached')) is bool and
                    (company_id is None or item.get('company_id') == company_id)):
                observed.append(item['cached'])
    return observed


def usage_summary(db, *, task_id=None, company_id=None, skill_name=None):
    rows = db.execute('''SELECT provider,model,company_id,skill_name,status,input_tokens,output_tokens,
        cached_tokens,estimated_cost,latency_ms FROM llm_usage
        WHERE (? IS NULL OR task_id=?) AND (? IS NULL OR company_id=?)
          AND (? IS NULL OR skill_name=?)''',
        (task_id, task_id, company_id, company_id, skill_name, skill_name)).fetchall()
    by_provider, by_skill, by_company = {}, {}, {}
    total = _empty()
    for row in rows:
        _record(total, row)
        _record(by_provider.setdefault(row['provider'], _empty()), row)
        _record(by_skill.setdefault(row['skill_name'], _empty()), row)
        _record(by_company.setdefault(str(row['company_id']) if row['company_id'] is not None
                                      else 'unattributed', _empty()), row)
    _finalize(total)
    total['by_provider'] = {key: _finalize(value) for key, value in sorted(by_provider.items())}
    total['by_skill'] = {key: _finalize(value) for key, value in sorted(by_skill.items())}
    total['by_company'] = {key: _finalize(value) for key, value in sorted(by_company.items())}
    observed = _cache_observations(db, task_id=task_id, company_id=company_id,
                                   skill_name=skill_name)
    total['cache_observed_items'] = len(observed)
    total['cache_hits'] = sum(observed)
    total['cache_hit_rate'] = _ratio_cache(observed)
    total['cache_hit_rate_scope'] = 'completed JEV Skill results'
    total['studio_agent_usage'] = None
    return total


def _ratio_cache(observed):
    return round(sum(observed) / len(observed), 4) if observed else None
