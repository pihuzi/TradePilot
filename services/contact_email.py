"""Separate source review, syntax checking and recorded delivery results."""

import re

from approval_service import record_approval
from task_runtime import now


def email_status(db, person):
    email = person['email']
    syntax = ('missing' if not email else 'valid' if re.fullmatch(
        r'[^\s@]+@[^\s@]+\.[^\s@]+', email) else 'invalid')
    check = db.execute('''SELECT status,source,reviewer,checked_at
        FROM contact_email_checks WHERE contact_id=? AND email=? ORDER BY id DESC LIMIT 1''',
        (person['id'], email)).fetchone()
    return {'email_format_status': syntax,
            'email_source_status': person['verification'],
            'email_delivery_status': check['status'] if check else 'unknown',
            'email_delivery_check': dict(check) if check else None}


def record_delivery_check(db, contact_id, status, source, reviewer):
    person = db.execute('SELECT * FROM contacts WHERE id=?', (contact_id,)).fetchone()
    if person is None or not person['email']:
        raise ValueError('联系人不存在或没有邮箱')
    if status not in ('deliverable', 'undeliverable', 'risky', 'unknown'):
        raise ValueError('无效投递验证状态')
    if not isinstance(source, str) or not source.strip():
        raise ValueError('投递验证必须记录来源')
    with db:
        record_approval(db, 'contact_delivery', contact_id, status, reviewer)
        db.execute('''INSERT INTO contact_email_checks
            (contact_id,email,status,source,reviewer,checked_at) VALUES(?,?,?,?,?,?)''',
            (contact_id, person['email'], status, source.strip(), reviewer.strip(), now()))
    return {'contact_id': contact_id, **email_status(db, person)}
