"""Idempotent bounce ingestion with conservative address suppression."""

from datetime import datetime

from services.sales_state import advance_sales
from services.suppression import add_suppression, suppression_reason
from task_runtime import now


SOFT_BOUNCE_LIMIT = 3


def record_bounce(db, draft_id, event_id, kind, provider, occurred_at):
    if not isinstance(event_id, str) or not event_id.strip():
        raise ValueError('退信事件 ID 必填')
    if kind not in ('hard', 'soft'):
        raise ValueError('退信类型必须为 hard 或 soft')
    if not isinstance(provider, str) or not provider.strip():
        raise ValueError('退信来源必填')
    try:
        instant = datetime.fromisoformat(occurred_at.replace('Z', '+00:00'))
        if instant.tzinfo is None:
            raise ValueError
    except (AttributeError, ValueError):
        raise ValueError('退信时间必须包含时区') from None
    existing = db.execute('SELECT * FROM bounce_records WHERE event_id=?',
                          (event_id.strip(),)).fetchone()
    if existing:
        if existing['draft_id'] != draft_id:
            raise ValueError('退信事件 ID 已关联其他草稿')
        draft = db.execute('SELECT company_id FROM outreach_drafts WHERE id=?',
                           (draft_id,)).fetchone()
        return {'bounce_id': existing['id'], 'kind': existing['kind'],
            'suppressed': bool(suppression_reason(db, draft['company_id'],
                                                  existing['recipient_email'])),
            'duplicate': True}
    target = db.execute('''SELECT d.company_id,d.contact_id,t.recipient_email,
        t.status AS task_status,
        j.status AS sales_status FROM outreach_drafts d
        JOIN contacts c ON c.id=d.contact_id
        JOIN send_tasks t ON t.draft_id=d.id
        JOIN sales_journeys j ON j.draft_id=d.id WHERE d.id=?''',
        (draft_id,)).fetchone()
    if target is None or target['task_status'] != 'submitted' or not target['recipient_email']:
        raise ValueError('退信必须关联已提交的发送任务')
    email = target['recipient_email'].casefold()
    with db:
        identifier = db.execute('''INSERT INTO bounce_records
            (draft_id,event_id,recipient_email,kind,provider,occurred_at,recorded_at)
            VALUES(?,?,?,?,?,?,?)''',
            (draft_id, event_id.strip(), email, kind, provider.strip(),
             occurred_at, now())).lastrowid
        soft_count = db.execute('''SELECT COUNT(*) FROM bounce_records
            WHERE recipient_email=? AND kind='soft' ''', (email,)).fetchone()[0]
        suppressed = kind == 'hard' or soft_count >= SOFT_BOUNCE_LIMIT
        db.execute('''INSERT INTO email_activities(draft_id,status,detail,created_at)
            VALUES(?,?,?,?)''',
            (draft_id, 'hard_bounce' if kind == 'hard' else 'soft_bounce',
             f'{provider}:{event_id}', now()))
        if suppressed:
            add_suppression(db, 'email', email,
                            'hard_bounce' if kind == 'hard' else 'repeated_soft_bounce',
                            f'bounce:{identifier}')
            db.execute('UPDATE contacts SET do_not_contact=1 WHERE id=?',
                       (target['contact_id'],))
            if target['sales_status'] == 'awaiting_reply':
                advance_sales(db, draft_id, 'bounced', kind)
            db.execute('''INSERT INTO conversion_events(company_id,event,note,created_at)
                VALUES(?,?,?,?)''',
                (target['company_id'], 'bounce', f'bounce:{identifier}', now()))
    return {'bounce_id': identifier, 'kind': kind, 'suppressed': suppressed,
            'duplicate': False}
