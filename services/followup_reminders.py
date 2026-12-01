"""Schedule and query human follow-up work without automatic outreach."""

from datetime import datetime, timezone


def _instant(value):
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError
    except (AttributeError, ValueError):
        raise ValueError('跟进时间必须是带时区的 ISO 时间戳') from None
    return parsed.astimezone(timezone.utc)


def schedule_followup(db, task_id, due_at, reason):
    _instant(due_at)
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError('跟进原因必填')
    task = db.execute('SELECT id,status FROM followup_tasks WHERE id=?',
                      (task_id,)).fetchone()
    if task is None or task['status'] != 'pending':
        raise ValueError('仅待处理任务可安排跟进时间')
    with db:
        db.execute('UPDATE followup_tasks SET due_at=?,due_reason=? WHERE id=?',
                   (due_at, reason.strip(), task_id))
    return {'task_id': task_id, 'due_at': due_at, 'due_reason': reason.strip()}


def due_followups(db, as_of=None, company_id=None):
    current = _instant(as_of) if as_of is not None else datetime.now(timezone.utc)
    if company_id is not None and db.execute('SELECT 1 FROM companies WHERE id=?',
                                             (company_id,)).fetchone() is None:
        raise ValueError('企业不存在')
    rows = db.execute('''SELECT * FROM followup_tasks WHERE status='pending'
        AND due_at IS NOT NULL AND (? IS NULL OR company_id=?) ORDER BY id''',
        (company_id, company_id))
    return [dict(item) for item in rows if _instant(item['due_at']) <= current]
