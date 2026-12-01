"""S4-04: durable send task identity and idempotency key."""

import sqlite3

VERSION = 24


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS send_tasks(
            task_id TEXT PRIMARY KEY,
            draft_id INTEGER NOT NULL UNIQUE REFERENCES outreach_drafts(id),
            idempotency_key TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL CHECK(status IN
                ('sending','submitted','uncertain','failed')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            error TEXT)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during send task migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
