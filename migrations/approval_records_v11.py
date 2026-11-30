"""S1-15: relate approval records to the initiating task."""
import sqlite3


VERSION = 11


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        columns = {column[1] for column in db.execute('PRAGMA table_info(approval_records)')}
        if 'task_id' not in columns:
            db.execute('''ALTER TABLE approval_records
                ADD COLUMN task_id TEXT REFERENCES task_runs(task_id)''')
        db.execute('''CREATE INDEX IF NOT EXISTS approvals_by_object
            ON approval_records(object_type,object_id,created_at)''')
        db.execute('''CREATE INDEX IF NOT EXISTS approvals_by_task
            ON approval_records(task_id)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during approval migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
