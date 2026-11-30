"""S1-14: durable audit trail for business status changes."""
import sqlite3


VERSION = 10


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS workflow_events(
            id INTEGER PRIMARY KEY,
            task_id TEXT REFERENCES task_runs(task_id),
            object_type TEXT NOT NULL,
            object_id INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            previous_status TEXT,
            new_status TEXT,
            created_at TEXT NOT NULL)''')
        db.execute('''CREATE INDEX IF NOT EXISTS workflow_events_by_object
            ON workflow_events(object_type,object_id,id)''')
        db.execute('''CREATE INDEX IF NOT EXISTS workflow_events_by_task
            ON workflow_events(task_id,id)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during workflow events migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
