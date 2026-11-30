"""S1-16: error diagnostics and explicit retry lineage."""
import sqlite3


VERSION = 12


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        columns = {column[1] for column in db.execute('PRAGMA table_info(task_runs)')}
        if 'error_type' not in columns:
            db.execute('ALTER TABLE task_runs ADD COLUMN error_type TEXT')
        if 'failure_reason' not in columns:
            db.execute('ALTER TABLE task_runs ADD COLUMN failure_reason TEXT')
        if 'retry_count' not in columns:
            db.execute('ALTER TABLE task_runs ADD COLUMN retry_count INTEGER NOT NULL DEFAULT 0')
        if 'retry_of_task_id' not in columns:
            db.execute('ALTER TABLE task_runs ADD COLUMN retry_of_task_id TEXT REFERENCES task_runs(task_id)')
        db.execute('''CREATE INDEX IF NOT EXISTS task_runs_by_retry_parent
            ON task_runs(retry_of_task_id)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during task errors migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
