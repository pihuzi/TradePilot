"""Ordered SQLite migration registry and per-version snapshots."""
import os
import sqlite3

from migrations import (company_master_v1, company_icp_v2, prospect_candidates_v3,
                        evidence_category_v4, evidence_criteria_v5, evidence_dedupe_v6,
                        evidence_status_v7, task_runs_v8, skill_runs_v9,
                        workflow_events_v10, approval_records_v11, task_errors_v12,
                        call_usage_v13, skill_version_v14, candidate_sources_v15,
                        inbound_replies_v16, candidate_signals_v17, paid_discovery_v18,
                        discovery_runs_v19, contact_source_v20, contact_email_v21,
                        sales_state_v22, outreach_approval_v23, send_tasks_v24,
                        send_control_v25, suppression_v26, bounces_v27,
                        reply_evidence_v28, followup_tasks_v29,
                        followup_due_v30, followup_approval_v31,
                        opportunities_v32, model_usage_v33, context_snapshots_v34,
                        jev_evaluations_v35, jev_reply_link_v36,
                        jev_provider_cache_v37, jev_global_review_v38, model_routes_v39)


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
    (14, 'skill-version-v14', skill_version_v14),
    (15, 'candidate-sources-v15', candidate_sources_v15),
    (16, 'inbound-replies-v16', inbound_replies_v16),
    (17, 'candidate-signals-v17', candidate_signals_v17),
    (18, 'paid-discovery-v18', paid_discovery_v18),
    (19, 'discovery-runs-v19', discovery_runs_v19),
    (20, 'contact-source-v20', contact_source_v20),
    (21, 'contact-email-v21', contact_email_v21),
    (22, 'sales-state-v22', sales_state_v22),
    (23, 'outreach-approval-v23', outreach_approval_v23),
    (24, 'send-tasks-v24', send_tasks_v24),
    (25, 'send-control-v25', send_control_v25),
    (26, 'suppression-v26', suppression_v26),
    (27, 'bounces-v27', bounces_v27),
    (28, 'reply-evidence-v28', reply_evidence_v28),
    (29, 'followup-tasks-v29', followup_tasks_v29),
    (30, 'followup-due-v30', followup_due_v30),
    (31, 'followup-approval-v31', followup_approval_v31),
    (32, 'opportunities-v32', opportunities_v32),
    (33, 'model-usage-v33', model_usage_v33),
    (34, 'context-snapshots-v34', context_snapshots_v34),
    (35, 'jev-evaluations-v35', jev_evaluations_v35),
    (36, 'jev-reply-link-v36', jev_reply_link_v36),
    (37, 'jev-provider-cache-v37', jev_provider_cache_v37),
    (38, 'jev-global-review-v38', jev_global_review_v38),
    (39, 'model-routes-v39', model_routes_v39),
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


SCHEMA = '''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS suppliers(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS icp_profiles(id INTEGER PRIMARY KEY, supplier_id INTEGER NOT NULL REFERENCES suppliers(id), version INTEGER NOT NULL, data TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft', created_at TEXT NOT NULL, UNIQUE(supplier_id,version));
CREATE TABLE IF NOT EXISTS companies(id INTEGER PRIMARY KEY, icp_id INTEGER NOT NULL REFERENCES icp_profiles(id), name TEXT NOT NULL, country TEXT, website TEXT NOT NULL, domain TEXT NOT NULL, industry TEXT, description TEXT, status TEXT NOT NULL DEFAULT 'discovered', score INTEGER, created_at TEXT NOT NULL, UNIQUE(icp_id,domain));
CREATE TABLE IF NOT EXISTS evidence_records(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), claim TEXT NOT NULL, excerpt TEXT NOT NULL, source_url TEXT NOT NULL, source_type TEXT NOT NULL, published_at TEXT, collected_at TEXT NOT NULL, status TEXT NOT NULL, confidence TEXT NOT NULL, verification TEXT NOT NULL, UNIQUE(company_id,source_url,excerpt));
CREATE TABLE IF NOT EXISTS contacts(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), name TEXT, job_title TEXT NOT NULL, email TEXT, source_url TEXT NOT NULL, verification TEXT NOT NULL DEFAULT 'unverified', do_not_contact INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS qualification_records(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), score INTEGER NOT NULL, rationale TEXT NOT NULL, decision TEXT NOT NULL, reviewer TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outreach_drafts(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), contact_id INTEGER NOT NULL REFERENCES contacts(id), subject TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS approval_records(id INTEGER PRIMARY KEY, object_type TEXT NOT NULL, object_id INTEGER NOT NULL, decision TEXT NOT NULL, reviewer TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS email_activities(id INTEGER PRIMARY KEY, draft_id INTEGER NOT NULL REFERENCES outreach_drafts(id), status TEXT NOT NULL, detail TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS followup_tasks(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), note TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS conversion_events(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), event TEXT NOT NULL, note TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS data_source_logs(id INTEGER PRIMARY KEY, company_id INTEGER REFERENCES companies(id), provider TEXT NOT NULL, operation TEXT NOT NULL, cost REAL NOT NULL, result TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cost_records(id INTEGER PRIMARY KEY, company_id INTEGER REFERENCES companies(id), provider TEXT NOT NULL, amount REAL NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS system_feedback(id INTEGER PRIMARY KEY, company_id INTEGER REFERENCES companies(id), note TEXT NOT NULL, created_at TEXT NOT NULL);
'''


def connect(path):
    db = sqlite3.connect(path)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        check_compatibility(db)
        had_companies = bool(db.execute('PRAGMA table_info(companies)').fetchall())
        backup_before_bootstrap(db, path, existing=had_companies)
        db.executescript(SCHEMA)
        upgrade(db, path, existing=had_companies)
        return db
    except Exception:
        db.close()
        raise
