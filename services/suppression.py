"""Persisted suppression rules applied before contact creation or outreach."""

from task_runtime import now


def add_suppression(db, scope, key, reason, source_ref=None):
    if scope not in ('email', 'company') or not isinstance(key, str) or not key.strip():
        raise ValueError('无效抑制目标')
    normalized = key.strip().casefold() if scope == 'email' else key.strip()
    db.execute('''INSERT OR IGNORE INTO suppression_entries
        (scope,key,reason,source_ref,created_at) VALUES(?,?,?,?,?)''',
        (scope, normalized, reason, source_ref, now()))


def suppression_reason(db, company_id, email=None):
    company = db.execute('''SELECT reason FROM suppression_entries
        WHERE scope='company' AND key=?''', (str(company_id),)).fetchone()
    if company:
        return company['reason']
    if email:
        address = db.execute('''SELECT reason FROM suppression_entries
            WHERE scope='email' AND key=?''', (email.casefold(),)).fetchone()
        if address:
            return address['reason']
    return None
