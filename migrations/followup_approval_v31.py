"""S4-15: human confirmation for important follow-up actions."""

import sqlite3

VERSION = 31


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS followup_approvals(
            id INTEGER PRIMARY KEY,
            task_id INTEGER NOT NULL REFERENCES followup_tasks(id),
            decision TEXT NOT NULL CHECK(decision IN ('approved','rejected')),
            reviewer TEXT NOT NULL,
            note TEXT NOT NULL,
            created_at TEXT NOT NULL)''')
        db.execute('CREATE INDEX IF NOT EXISTS followup_approvals_task ON followup_approvals(task_id,id)')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during follow-up approval migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
