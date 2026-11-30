"""Track each CLI or chat invocation independently of resumable business runs."""
from datetime import datetime, timezone
from uuid import uuid4
from contextvars import ContextVar


_active_task_id = ContextVar('tradepilot_active_task_id', default=None)


def current_task_id():
    return _active_task_id.get()


def now():
    return datetime.now(timezone.utc).isoformat()


def begin_task(db, task_type, retry_of_task_id=None, task_id=None):
    retry_count = 0
    if retry_of_task_id is not None:
        previous = db.execute('''SELECT task_type,status,retry_count FROM task_runs
            WHERE task_id=?''', (retry_of_task_id,)).fetchone()
        if previous is None or previous['task_type'] != task_type or previous['status'] != 'failed':
            raise ValueError('只能重试同类型的失败任务')
        retry_count = previous['retry_count'] + 1
    task_id = task_id or str(uuid4())
    with db:
        db.execute('''INSERT INTO task_runs(task_id,task_type,status,created_at,
            retry_count,retry_of_task_id)
            VALUES(?,?,'running',?,?,?)''',
            (task_id, task_type, now(), retry_count, retry_of_task_id))
    _active_task_id.set(task_id)
    return task_id


def finish_task(db, task_id, status, error=None):
    if status not in ('completed', 'failed'):
        raise ValueError('无效任务状态')
    with db:
        db.execute('''UPDATE task_runs SET status=?,finished_at=?,error_type=?,failure_reason=?
            WHERE task_id=? AND status='running' ''',
            (status, now(), type(error).__name__ if error is not None else None,
             str(error) if error is not None else None, task_id))
    if _active_task_id.get() == task_id:
        _active_task_id.set(None)
