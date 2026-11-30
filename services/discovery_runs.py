"""Persist the exact strategy and observed Provider findings for discovery."""

import json
from uuid import uuid4

from task_runtime import current_task_id, now


def begin_discovery_run(db, icp_id, strategy, providers):
    identifier = str(uuid4())
    task_id = current_task_id()
    with db:
        db.execute('''INSERT INTO discovery_runs(discovery_run_id,task_id,icp_id,
            strategy_json,providers_json,status,started_at)
            VALUES(?,?,?,?,?,'running',?)''',
            (identifier, task_id, icp_id, json.dumps(strategy, ensure_ascii=False),
             json.dumps([provider.name for provider in providers], ensure_ascii=False), now()))
    return identifier


def finish_discovery_run(db, identifier, *, findings=None, candidate_ids=None, error=None):
    if error is None:
        status, code, message = 'completed', None, None
        saved = {'candidate_ids': candidate_ids or [], 'findings': findings or []}
        results = json.dumps(saved, ensure_ascii=False, default=str)
    else:
        status = 'failed'
        code = getattr(error, 'code', type(error).__name__)
        message = str(error)
        results = None
    with db:
        db.execute('''UPDATE discovery_runs SET status=?,results_json=?,finished_at=?,
            error_code=?,error_message=? WHERE discovery_run_id=? AND status='running' ''',
            (status, results, now(), code, message, identifier))
