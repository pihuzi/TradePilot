"""Aggregate recorded model usage without treating unknown cost as zero."""


def usage_summary(db, *, task_id=None, company_id=None, skill_name=None):
    rows = db.execute('''SELECT provider,model,status,input_tokens,output_tokens,
        cached_tokens,estimated_cost,latency_ms FROM llm_usage
        WHERE (? IS NULL OR task_id=?) AND (? IS NULL OR company_id=?)
          AND (? IS NULL OR skill_name=?)''',
        (task_id, task_id, company_id, company_id, skill_name, skill_name)).fetchall()
    by_provider = {}
    for row in rows:
        item = by_provider.setdefault(row['provider'], {'calls': 0, 'failed': 0,
            'input_tokens': 0, 'output_tokens': 0, 'cached_tokens': 0,
            'known_cost': 0.0, 'unknown_cost_calls': 0, 'latency_ms': 0})
        item['calls'] += 1
        item['failed'] += row['status'] == 'failed'
        item['input_tokens'] += row['input_tokens'] or 0
        item['output_tokens'] += row['output_tokens'] or 0
        item['cached_tokens'] += row['cached_tokens'] or 0
        item['latency_ms'] += row['latency_ms']
        if row['estimated_cost'] is None:
            item['unknown_cost_calls'] += 1
        else:
            item['known_cost'] += row['estimated_cost']
    for item in by_provider.values():
        item['known_cost'] = round(item['known_cost'], 6)
    return {'calls': len(rows), 'input_tokens': sum(item['input_tokens'] for item in by_provider.values()),
            'output_tokens': sum(item['output_tokens'] for item in by_provider.values()),
            'cached_tokens': sum(item['cached_tokens'] for item in by_provider.values()),
            'known_cost': round(sum(item['known_cost'] for item in by_provider.values()), 6),
            'unknown_cost_calls': sum(item['unknown_cost_calls'] for item in by_provider.values()),
            'by_provider': dict(sorted(by_provider.items()))}
