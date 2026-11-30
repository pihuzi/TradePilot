"""S1-12: durable top-level business task executions."""
import sqlite3


VERSION = 8


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS task_runs(
            task_id TEXT PRIMARY KEY,
            task_type TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('running','completed','failed')),
            created_at TEXT NOT NULL,
            finished_at TEXT)''')
        db.execute('''CREATE INDEX IF NOT EXISTS task_runs_by_type_time
            ON task_runs(task_type,created_at)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during task runs migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
