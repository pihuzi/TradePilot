"""Import known-contact replies and create human follow-up tasks."""

from datetime import datetime
import re

from task_runtime import now


def classify_reply(subject, body):
    text = f'{subject} {body}'.casefold()
    rules = (
        ('unsubscribe', ('unsubscribe', 'remove me', 'do not contact')),
        ('negative', ('not interested', 'no interest', 'stop emailing')),
        ('quote', ('quote', 'quotation', 'pricing', 'price list')),
        ('sample', ('sample', 'prototype')),
        ('technical', ('technical', 'specification', 'datasheet')),
        ('referral', ('contact my colleague', 'speak to', 'forwarded to')),
        ('positive', ('interested', 'let us discuss', 'send details')),
    )
    return next((category for category, terms in rules
                 if any(term in text for term in terms)), 'unknown')


def import_reply(db, data):
    from services.suppression import add_suppression
    from services.sales_state import advance_sales
    for key in ('company_id', 'message_id', 'from_email', 'subject', 'body', 'received_at'):
        if key not in data:
            raise ValueError(f'Missing reply field: {key}')
    message_id = data['message_id']
    if not isinstance(message_id, str) or not message_id.strip():
        raise ValueError('message_id must be nonempty')
    existing = db.execute('SELECT id,company_id,category FROM inbound_replies WHERE message_id=?',
                          (message_id,)).fetchone()
    if existing:
        if existing['company_id'] != data['company_id']:
            raise ValueError('message_id already belongs to another company')
        return {'reply_id': existing['id'], 'category': existing['category'],
                'duplicate': True, 'next_step': '已导入，无需重复处理'}
    email = data['from_email']
    if not isinstance(email, str) or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        raise ValueError('from_email is invalid')
    if not isinstance(data['subject'], str) or not isinstance(data['body'], str) or len(data['body']) > 100_000:
        raise ValueError('subject/body must be text; body max 100000 characters')
    raw_message = data.get('raw_message')
    if raw_message is not None and (not isinstance(raw_message, str)
                                    or len(raw_message) > 200_000):
        raise ValueError('raw_message must be text; max 200000 characters')
    received_at = data['received_at']
    try:
        parsed = datetime.fromisoformat(received_at.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError
    except (AttributeError, ValueError):
        raise ValueError('received_at must include a timezone') from None
    contact = db.execute('SELECT id FROM contacts WHERE company_id=? AND lower(email)=lower(?)',
                         (data['company_id'], email)).fetchone()
    if contact is None:
        raise ValueError('Reply sender must match a known company contact')
    explicit_task_id = data.get('send_task_id')
    if explicit_task_id is not None:
        target = db.execute('''SELECT t.task_id,t.draft_id,j.status AS sales_status
            FROM send_tasks t JOIN sales_journeys j ON j.draft_id=t.draft_id
            WHERE t.task_id=? AND j.company_id=? AND j.contact_id=?
              AND lower(t.recipient_email)=lower(?) AND t.status='submitted' ''',
            (explicit_task_id, data['company_id'], contact['id'], email)).fetchone()
        if target is None:
            raise ValueError('回复引用的发送任务与企业或联系人不匹配')
        association_method = 'explicit'
    else:
        target = db.execute('''SELECT t.task_id,t.draft_id,j.status AS sales_status
            FROM send_tasks t JOIN sales_journeys j ON j.draft_id=t.draft_id
            WHERE j.company_id=? AND j.contact_id=?
              AND lower(t.recipient_email)=lower(?) AND t.status='submitted'
            ORDER BY t.created_at DESC,j.draft_id DESC LIMIT 1''',
            (data['company_id'], contact['id'], email)).fetchone()
        association_method = 'latest_contact_send' if target else None
    category = classify_reply(data['subject'], data['body'])
    provider = data.get('source_provider', 'manual_import')
    if not isinstance(provider, str) or not provider.strip():
        raise ValueError('source_provider must be nonempty')
    with db:
        reply_id = db.execute('''INSERT INTO inbound_replies(company_id,contact_id,message_id,
            source_provider,from_email,subject,body,category,received_at,imported_at,
            raw_message,send_task_id,association_method)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (data['company_id'], contact['id'], message_id.strip(), provider, email,
             data['subject'], data['body'], category, received_at, now(),
             raw_message, target['task_id'] if target else None,
             association_method)).lastrowid
        event = {'positive': 'reply_positive', 'negative': 'reply_negative',
                 'unsubscribe': 'unsubscribe', 'quote': 'quote'}.get(category)
        if event:
            db.execute('INSERT INTO conversion_events(company_id,event,note,created_at) VALUES(?,?,?,?)',
                       (data['company_id'], event, f'inbound_reply:{reply_id}', now()))
        if category in ('positive', 'quote', 'sample', 'technical', 'referral'):
            db.execute('''INSERT INTO followup_tasks
                (company_id,note,created_at,reply_id,action_type) VALUES(?,?,?,?,?)''',
                (data['company_id'],
                 f'人工处理 {category} 回复 #{reply_id}；不得自动承诺价格或交期',
                 now(), reply_id, category))
        if category in ('negative', 'unsubscribe'):
            db.execute('UPDATE contacts SET do_not_contact=1 WHERE id=?', (contact['id'],))
        if category == 'unsubscribe':
            add_suppression(db, 'email', email, 'unsubscribe', f'inbound_reply:{reply_id}')
            add_suppression(db, 'company', str(data['company_id']),
                            'unsubscribe', f'inbound_reply:{reply_id}')
        transition = {'positive': 'positive_reply', 'quote': 'positive_reply',
                      'sample': 'positive_reply', 'referral': 'positive_reply',
                      'technical': 'follow_up_due', 'negative': 'negative_reply',
                      'unsubscribe': 'unsubscribed'}.get(category)
        if target and target['sales_status'] == 'awaiting_reply' and transition:
            advance_sales(db, target['draft_id'], transition,
                          f'inbound_reply:{reply_id}')
    return {'reply_id': reply_id, 'category': category, 'duplicate': False,
            'next_step': '人工核对分类和回复内容后处理' if category != 'unknown' else '人工分类并决定下一步'}


def reply_evidence(db, reply_id):
    reply = db.execute('SELECT * FROM inbound_replies WHERE id=?',
                       (reply_id,)).fetchone()
    if reply is None:
        raise ValueError('回复不存在')
    activities = ([dict(item) for item in db.execute('''SELECT a.id,a.status,a.detail,a.created_at
        FROM email_activities a JOIN send_tasks t ON t.draft_id=a.draft_id
        WHERE t.task_id=? ORDER BY a.id''', (reply['send_task_id'],))]
        if reply['send_task_id'] else [])
    return {**dict(reply), 'reply_id': reply['id'], 'outbound_activities': activities}


def followup_list(db, company_id):
    if db.execute('SELECT 1 FROM companies WHERE id=?', (company_id,)).fetchone() is None:
        raise ValueError('企业不存在')
    return [dict(item) for item in db.execute('''SELECT * FROM followup_tasks
        WHERE company_id=? ORDER BY id''', (company_id,))]
