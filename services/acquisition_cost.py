"""Classify recorded spend without replacing unknown prices with zero."""


def _category(provider, model):
    name = provider.lower()
    if model or any(part in name for part in ('openai', 'anthropic', 'model', 'llm')):
        return 'model'
    if any(part in name for part in ('smtp', 'email', 'mailgun', 'sendgrid', 'ses')):
        return 'email'
    if any(part in name for part in ('search', 'bing', 'google', 'serp', 'brave')):
        return 'search'
    if any(part in name for part in ('apollo', 'hunter', 'directory', 'data', 'enrich')):
        return 'data'
    return 'unclassified'


def acquisition_cost(db, qualified_count, *, start=None, end=None):
    categories = {name: {'known_usd': 0, 'known_other_currencies': {},
                         'unknown_cost_calls': 0, 'call_count': 0}
                  for name in ('search', 'data', 'model', 'email', 'unclassified')}
    for row in db.execute('''SELECT provider,model,call_count,amount,currency FROM call_usage
        WHERE (? IS NULL OR created_at>=?) AND (? IS NULL OR created_at<?)''',
        (start, start, end, end)):
        item = categories[_category(row['provider'], row['model'])]
        item['call_count'] += row['call_count']
        if row['amount'] is None:
            item['unknown_cost_calls'] += row['call_count']
        elif row['currency'] == 'USD':
            item['known_usd'] += row['amount']
        else:
            currency = row['currency']
            item['known_other_currencies'][currency] = (
                item['known_other_currencies'].get(currency, 0) + row['amount'])
    # Legacy records have no currency field; their existing report treats them as USD.
    for row in db.execute('''SELECT provider,amount FROM cost_records
        WHERE (? IS NULL OR created_at>=?) AND (? IS NULL OR created_at<?)''',
        (start, start, end, end)):
        categories[_category(row['provider'], None)]['known_usd'] += row['amount']
    other = {}
    for item in categories.values():
        item['known_usd'] = round(item['known_usd'], 6)
        for currency, amount in item['known_other_currencies'].items():
            item['known_other_currencies'][currency] = round(amount, 6)
            other[currency] = round(other.get(currency, 0) + amount, 6)
    known_usd = round(sum(item['known_usd'] for item in categories.values()), 6)
    unknown = sum(item['unknown_cost_calls'] for item in categories.values())
    per_qualified = round(known_usd / qualified_count, 6) if qualified_count else None
    return {'scope': 'global', 'by_category': categories, 'known_usd': known_usd,
            'known_other_currencies': dict(sorted(other.items())),
            'unknown_cost_calls': unknown,
            'total_cost_complete': unknown == 0 and not other,
            'effective_customer_definition': 'qualified_company',
            'qualified_companies': qualified_count,
            'per_qualified_known_usd': per_qualified,
            'per_qualified': per_qualified,
            'note': '单位成本仅含已知 USD 费用；未知价格和其他币种未换算'}
