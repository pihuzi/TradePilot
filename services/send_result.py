"""Read SMTP submission separately from observed delivery outcomes."""


def send_result(db, send_task_id):
    task = db.execute('SELECT * FROM send_tasks WHERE task_id=?',
                      (send_task_id,)).fetchone()
    if task is None:
        raise ValueError('发送任务不存在')
    bounce = db.execute('''SELECT id,kind,provider,occurred_at
        FROM bounce_records WHERE draft_id=? ORDER BY CASE kind WHEN 'hard' THEN 0 ELSE 1 END,id DESC LIMIT 1''',
        (task['draft_id'],)).fetchone()
    delivery = ('bounced' if bounce and bounce['kind'] == 'hard' else
                'soft_bounce' if bounce else 'unknown')
    return {'send_task_id': task['task_id'], 'draft_id': task['draft_id'],
            'recipient_email': task['recipient_email'],
            'submission_status': task['status'],
            'transport_status': ('accepted_by_smtp' if task['status'] == 'submitted'
                                 else 'not_confirmed'),
            'delivery_status': delivery,
            'bounce_kind': bounce['kind'] if bounce else None,
            'bounce_event_id': bounce['id'] if bounce else None,
            'note': 'SMTP 接受提交不代表收件服务器已送达或收件人已阅读'}
