"""S3-08: durable, reproducible discovery run records."""

import sqlite3

VERSION = 19


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS discovery_runs(
            discovery_run_id TEXT PRIMARY KEY,
            task_id TEXT REFERENCES task_runs(task_id),
            icp_id INTEGER NOT NULL REFERENCES icp_profiles(id),
            strategy_json TEXT NOT NULL,
            providers_json TEXT NOT NULL,
            results_json TEXT,
            status TEXT NOT NULL CHECK(status IN ('running','completed','failed')),
            started_at TEXT NOT NULL,
            finished_at TEXT,
            error_code TEXT,
            error_message TEXT)''')
        db.execute('CREATE INDEX IF NOT EXISTS discovery_runs_icp_time ON discovery_runs(icp_id,started_at)')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during discovery run migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
