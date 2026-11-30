"""S1-17: metered calls and known or unknown cost per task."""
import sqlite3


VERSION = 13


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS call_usage(
            id INTEGER PRIMARY KEY,
            task_id TEXT REFERENCES task_runs(task_id),
            provider TEXT NOT NULL,
            model TEXT,
            call_count INTEGER NOT NULL CHECK(call_count > 0),
            input_units INTEGER CHECK(input_units IS NULL OR input_units >= 0),
            output_units INTEGER CHECK(output_units IS NULL OR output_units >= 0),
            amount REAL CHECK(amount IS NULL OR amount >= 0),
            currency TEXT NOT NULL DEFAULT 'USD',
            created_at TEXT NOT NULL)''')
        db.execute('''CREATE INDEX IF NOT EXISTS call_usage_by_task
            ON call_usage(task_id,created_at)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during call usage migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
