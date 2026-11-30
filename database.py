"""Ordered SQLite migration registry and per-version snapshots."""
import os
import sqlite3

from migrations import (company_master_v1, company_icp_v2, prospect_candidates_v3,
                        evidence_category_v4, evidence_criteria_v5, evidence_dedupe_v6,
                        evidence_status_v7, task_runs_v8, skill_runs_v9,
                        workflow_events_v10, approval_records_v11, task_errors_v12,
                        call_usage_v13)


MIGRATIONS = (
    (1, 'company-master-v1', company_master_v1),
    (2, 'company-icp-v2', company_icp_v2),
    (3, 'candidates-v3', prospect_candidates_v3),
    (4, 'evidence-category-v4', evidence_category_v4),
    (5, 'evidence-criteria-v5', evidence_criteria_v5),
    (6, 'evidence-dedupe-v6', evidence_dedupe_v6),
    (7, 'evidence-status-v7', evidence_status_v7),
    (8, 'task-runs-v8', task_runs_v8),
    (9, 'skill-runs-v9', skill_runs_v9),
    (10, 'workflow-events-v10', workflow_events_v10),
    (11, 'approval-records-v11', approval_records_v11),
    (12, 'task-errors-v12', task_errors_v12),
    (13, 'call-usage-v13', call_usage_v13),
)
LATEST_VERSION = MIGRATIONS[-1][0]


def version(db):
    return db.execute('PRAGMA user_version').fetchone()[0]


def check_compatibility(db):
    current = version(db)
    if current > LATEST_VERSION:
        raise ValueError(f'数据库版本 {current} 高于当前代码支持的 {LATEST_VERSION}')
    return current


def backup_before_bootstrap(db, path, *, existing):
    if existing and version(db) < MIGRATIONS[0][0]:
        backup_path = path + f'.pre-{MIGRATIONS[0][1]}.bak'
        if not os.path.exists(backup_path):
            with sqlite3.connect(backup_path) as backup:
                db.backup(backup)


def upgrade(db, path, *, existing):
    current = check_compatibility(db)
    for target, slug, module in MIGRATIONS:
        if current >= target:
            continue
        if existing:
            backup_path = path + f'.pre-{slug}.bak'
            if not os.path.exists(backup_path):
                with sqlite3.connect(backup_path) as backup:
                    db.backup(backup)
        module.migrate(db)
        current = version(db)
        if current != target:
            raise RuntimeError(f'迁移 {slug} 未设置预期版本 {target}，实际为 {current}')
    return current
