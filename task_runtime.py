"""Track each CLI or chat invocation independently of resumable business runs."""
from datetime import datetime, timezone
from uuid import uuid4
from contextvars import ContextVar


_active_task_id = ContextVar('tradepilot_active_task_id', default=None)


def current_task_id():
    return _active_task_id.get()


def now():
    return datetime.now(timezone.utc).isoformat()


def begin_task(db, task_type):
    task_id = str(uuid4())
    with db:
        db.execute('''INSERT INTO task_runs(task_id,task_type,status,created_at)
            VALUES(?,?,'running',?)''', (task_id, task_type, now()))
    _active_task_id.set(task_id)
    return task_id


def finish_task(db, task_id, status):
    if status not in ('completed', 'failed'):
        raise ValueError('无效任务状态')
    with db:
        db.execute('''UPDATE task_runs SET status=?,finished_at=?
            WHERE task_id=? AND status='running' ''', (status, now(), task_id))
    if _active_task_id.get() == task_id:
        _active_task_id.set(None)
