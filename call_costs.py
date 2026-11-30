"""Record actual provider calls; keep unknown prices distinct from zero."""
import math

from task_runtime import current_task_id, now


def record_usage(db, *, provider, model=None, call_count=1, input_units=None,
                 output_units=None, amount=None, currency='USD'):
    if not isinstance(provider, str) or not provider.strip():
        raise ValueError('provider 不能为空')
    if not isinstance(call_count, int) or isinstance(call_count, bool) or call_count < 1:
        raise ValueError('call_count 必须为正整数')
    for value in (input_units, output_units):
        if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
            raise ValueError('调用量必须为非负整数')
    if amount is not None and (not isinstance(amount, (int, float)) or
                               isinstance(amount, bool) or not math.isfinite(amount) or amount < 0):
        raise ValueError('费用必须为非负有限数字')
    if not isinstance(currency, str) or len(currency) != 3 or not currency.isalpha():
        raise ValueError('currency 必须是三字母币种代码')
    currency = currency.upper()
    task_id = current_task_id()
    if task_id and not db.execute('SELECT 1 FROM task_runs WHERE task_id=?', (task_id,)).fetchone():
        task_id = None
    with db:
        return db.execute('''INSERT INTO call_usage(task_id,provider,model,call_count,
            input_units,output_units,amount,currency,created_at)
            VALUES(?,?,?,?,?,?,?,?,?)''',
            (task_id, provider.strip(), model, call_count, input_units, output_units,
             amount, currency, now())).lastrowid


def task_cost(db, task_id):
    if not db.execute('SELECT 1 FROM task_runs WHERE task_id=?', (task_id,)).fetchone():
        raise ValueError('任务不存在')
    rows = db.execute('''SELECT provider,model,call_count,input_units,output_units,
        amount,currency FROM call_usage WHERE task_id=? ORDER BY id''', (task_id,)).fetchall()
    by_currency = {}
    for row in rows:
        if row['amount'] is not None:
            by_currency[row['currency']] = round(
                by_currency.get(row['currency'], 0) + row['amount'], 6)
    return {'task_id': task_id,
            'call_count': sum(row['call_count'] for row in rows),
            'input_units': sum(row['input_units'] or 0 for row in rows),
            'output_units': sum(row['output_units'] or 0 for row in rows),
            'known_cost': by_currency.get('USD', 0),
            'known_cost_by_currency': dict(sorted(by_currency.items())),
            'unknown_cost_calls': sum(row['call_count'] for row in rows if row['amount'] is None),
            'providers': sorted({row['provider'] for row in rows}),
            'usage': [dict(row) for row in rows]}
