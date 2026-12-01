"""One transition vocabulary for outreach, replies and opportunity work."""

from task_runtime import now


TRANSITIONS = {
    'draft': {'pending_approval', 'rejected'},
    'pending_approval': {'approved', 'rejected'},
    'approved': {'sending', 'suppressed'},
    'sending': {'sent', 'failed', 'suppressed'},
    'sent': {'awaiting_reply', 'bounced'},
    'awaiting_reply': {'positive_reply', 'negative_reply', 'follow_up_due',
                       'bounced', 'unsubscribed', 'suppressed'},
    'positive_reply': {'opportunity', 'follow_up_due', 'closed', 'suppressed'},
    'negative_reply': {'closed', 'suppressed'},
    'follow_up_due': {'awaiting_reply', 'positive_reply', 'negative_reply',
                      'opportunity', 'closed', 'suppressed'},
    'opportunity': {'closed', 'suppressed'},
    'failed': {'sending', 'suppressed'},
    'bounced': {'closed', 'suppressed'},
    'rejected': set(),
    'unsubscribed': set(),
    'suppressed': set(),
    'closed': set(),
}


def start_sales_journey(db, draft_id, company_id, contact_id):
    timestamp = now()
    db.execute('''INSERT INTO sales_journeys
        (draft_id,company_id,contact_id,status,updated_at) VALUES(?,?,?,?,?)''',
        (draft_id, company_id, contact_id, 'draft', timestamp))
    db.execute('''INSERT INTO sales_journey_events(draft_id,status,created_at)
        VALUES(?,?,?)''', (draft_id, 'draft', timestamp))
    advance_sales(db, draft_id, 'pending_approval')


def advance_sales(db, draft_id, target, reason=None):
    current = db.execute('SELECT status FROM sales_journeys WHERE draft_id=?',
                         (draft_id,)).fetchone()
    if current is None:
        raise ValueError('销售流程不存在')
    if target not in TRANSITIONS[current['status']]:
        raise ValueError(f"不允许销售状态 {current['status']} → {target}")
    timestamp = now()
    db.execute('UPDATE sales_journeys SET status=?,updated_at=? WHERE draft_id=?',
               (target, timestamp, draft_id))
    db.execute('''INSERT INTO sales_journey_events(draft_id,status,reason,created_at)
        VALUES(?,?,?,?)''', (draft_id, target, reason, timestamp))


def sales_state(db, draft_id):
    journey = db.execute('SELECT * FROM sales_journeys WHERE draft_id=?',
                         (draft_id,)).fetchone()
    if journey is None:
        raise ValueError('销售流程不存在')
    return {**dict(journey), 'history': [dict(event) for event in db.execute(
        'SELECT status,reason,created_at FROM sales_journey_events WHERE draft_id=? ORDER BY id',
        (draft_id,))]}


def company_sales_states(db, company_id):
    return [sales_state(db, item['draft_id']) for item in db.execute(
        'SELECT draft_id FROM sales_journeys WHERE company_id=? ORDER BY draft_id',
        (company_id,))]
