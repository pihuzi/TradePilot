"""Human-owned opportunity records and stage history."""

from approval_service import record_approval
from services.sales_state import advance_sales
from task_runtime import now


NEXT_STAGES = {
    'new': {'discovery', 'lost'},
    'discovery': {'proposal', 'lost'},
    'proposal': {'won', 'lost'},
    'won': set(),
    'lost': set(),
}


def create_opportunity(db, company_id, reply_id, owner, title):
    reply = db.execute('SELECT * FROM inbound_replies WHERE id=? AND company_id=?',
                       (reply_id, company_id)).fetchone()
    if reply is None or reply['category'] not in ('positive', 'quote', 'sample',
                                                  'technical', 'referral'):
        raise ValueError('商机必须关联该企业的积极业务回复')
    if not isinstance(owner, str) or not owner.strip():
        raise ValueError('商机负责人必填')
    if not isinstance(title, str) or not title.strip():
        raise ValueError('商机标题必填')
    with db:
        timestamp = now()
        identifier = db.execute('''INSERT INTO opportunities
            (company_id,reply_id,owner,title,stage,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?)''',
            (company_id, reply_id, owner.strip(), title.strip(), 'new',
             timestamp, timestamp)).lastrowid
        db.execute('''INSERT INTO opportunity_events
            (opportunity_id,stage,reviewer,note,created_at) VALUES(?,?,?,?,?)''',
            (identifier, 'new', owner.strip(), f'created_from_reply:{reply_id}',
             timestamp))
        db.execute('''INSERT INTO conversion_events(company_id,event,note,created_at)
            VALUES(?,?,?,?)''',
            (company_id, 'opportunity', f'opportunity:{identifier}', timestamp))
        if reply['send_task_id']:
            journey = db.execute('''SELECT j.status,t.draft_id FROM sales_journeys j
                JOIN send_tasks t ON t.draft_id=j.draft_id WHERE t.task_id=?''',
                (reply['send_task_id'],)).fetchone()
            if journey and journey['status'] in ('positive_reply', 'follow_up_due'):
                advance_sales(db, journey['draft_id'], 'opportunity',
                              f'opportunity:{identifier}')
        record_approval(db, 'opportunity', identifier, 'created', owner)
    return {'opportunity_id': identifier, 'company_id': company_id,
            'reply_id': reply_id, 'stage': 'new'}


def update_opportunity(db, opportunity_id, stage, reviewer, note=''):
    item = db.execute('SELECT * FROM opportunities WHERE id=?',
                      (opportunity_id,)).fetchone()
    if item is None or stage not in NEXT_STAGES[item['stage']]:
        raise ValueError('商机阶段转换不允许')
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError('商机更新需要审核人')
    with db:
        timestamp = now()
        db.execute('UPDATE opportunities SET stage=?,updated_at=? WHERE id=?',
                   (stage, timestamp, opportunity_id))
        db.execute('''INSERT INTO opportunity_events
            (opportunity_id,stage,reviewer,note,created_at) VALUES(?,?,?,?,?)''',
            (opportunity_id, stage, reviewer.strip(), note, timestamp))
    return {'opportunity_id': opportunity_id, 'stage': stage}


def list_opportunities(db, company_id):
    if db.execute('SELECT 1 FROM companies WHERE id=?', (company_id,)).fetchone() is None:
        raise ValueError('企业不存在')
    return [dict(item) for item in db.execute('''SELECT * FROM opportunities
        WHERE company_id=? ORDER BY id''', (company_id,))]
