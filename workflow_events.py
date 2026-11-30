"""Append business state changes within their owning database transaction."""
from task_runtime import current_task_id, now


def record_transition(db, object_type, object_id, before, after):
    if before == after:
        return
    task_id = current_task_id()
    if task_id and not db.execute('SELECT 1 FROM task_runs WHERE task_id=?', (task_id,)).fetchone():
        task_id = None
    db.execute('''INSERT INTO workflow_events(task_id,object_type,object_id,event_type,
        previous_status,new_status,created_at) VALUES(?,?,?,'status_changed',?,?,?)''',
        (task_id, object_type, object_id, before, after, now()))
