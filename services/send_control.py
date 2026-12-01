"""Persistent, auditable stop control for new mail sends."""

from approval_service import record_approval
from task_runtime import now


def is_stopped(db):
    item = db.execute('SELECT stopped FROM send_control WHERE id=1').fetchone()
    return bool(item and item['stopped'])


def set_send_stop(db, stopped, reviewer):
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError('停止或恢复发送需要审核人')
    with db:
        db.execute('UPDATE send_control SET stopped=?,reviewer=?,updated_at=? WHERE id=1',
                   (int(stopped), reviewer.strip(), now()))
        record_approval(db, 'send_control', 1,
                        'stopped' if stopped else 'resumed', reviewer)
    return {'stopped': bool(stopped), 'reviewer': reviewer.strip()}
