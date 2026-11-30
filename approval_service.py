"""Write auditable human decisions without changing their business meaning."""
from task_runtime import current_task_id, now


def record_approval(db, object_type, object_id, decision, reviewer):
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError('缺少必填字段: reviewer')
    task_id = current_task_id()
    if task_id and not db.execute('SELECT 1 FROM task_runs WHERE task_id=?', (task_id,)).fetchone():
        task_id = None
    return db.execute('''INSERT INTO approval_records(
        object_type,object_id,decision,reviewer,created_at,task_id)
        VALUES(?,?,?,?,?,?)''',
        (object_type, object_id, decision, reviewer.strip(), now(), task_id)).lastrowid
