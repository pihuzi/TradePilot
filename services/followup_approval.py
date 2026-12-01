"""Human review gate for quote, sample and other important actions."""

from approval_service import record_approval
from task_runtime import now


IMPORTANT_ACTIONS = {'quote', 'sample', 'technical'}


def confirm_followup(db, task_id, reviewer, decision, note):
    task = db.execute('SELECT id,status FROM followup_tasks WHERE id=?',
                      (task_id,)).fetchone()
    if task is None or task['status'] != 'pending':
        raise ValueError('仅待处理任务可确认')
    if decision not in ('approved', 'rejected'):
        raise ValueError('确认决定必须为 approved 或 rejected')
    if not isinstance(note, str) or not note.strip():
        raise ValueError('人工确认备注必填')
    with db:
        record_approval(db, 'followup', task_id, decision, reviewer)
        identifier = db.execute('''INSERT INTO followup_approvals
            (task_id,decision,reviewer,note,created_at) VALUES(?,?,?,?,?)''',
            (task_id, decision, reviewer.strip(), note.strip(), now())).lastrowid
    return {'task_id': task_id, 'approval_id': identifier,
            'approval_status': decision, 'reviewer': reviewer.strip()}


def complete_followup(db, task_id, reviewer):
    task = db.execute('SELECT * FROM followup_tasks WHERE id=?',
                      (task_id,)).fetchone()
    if task is None or task['status'] != 'pending':
        raise ValueError('仅待处理任务可完成')
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError('完成任务需要处理人')
    if task['action_type'] in IMPORTANT_ACTIONS:
        approval = db.execute('''SELECT decision FROM followup_approvals
            WHERE task_id=? ORDER BY id DESC LIMIT 1''', (task_id,)).fetchone()
        if approval is None or approval['decision'] != 'approved':
            raise ValueError('重要回复动作必须先经人工确认')
    with db:
        db.execute("UPDATE followup_tasks SET status='completed' WHERE id=?", (task_id,))
    return {'task_id': task_id, 'status': 'completed',
            'handled_by': reviewer.strip()}
