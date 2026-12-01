"""S4-14: schedule human follow-up with a reason."""

import sqlite3

VERSION = 30


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        columns = {column[1] for column in db.execute('PRAGMA table_info(followup_tasks)')}
        if 'due_at' not in columns:
            db.execute('ALTER TABLE followup_tasks ADD COLUMN due_at TEXT')
        if 'due_reason' not in columns:
            db.execute('ALTER TABLE followup_tasks ADD COLUMN due_reason TEXT')
        db.execute('CREATE INDEX IF NOT EXISTS followup_due_status ON followup_tasks(status,due_at)')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during follow-up due migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
