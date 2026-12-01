"""S4-08: provider bounce events linked to drafts and addresses."""

import sqlite3

VERSION = 27


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        columns = {column[1] for column in db.execute('PRAGMA table_info(send_tasks)')}
        if 'recipient_email' not in columns:
            db.execute('ALTER TABLE send_tasks ADD COLUMN recipient_email TEXT')
        db.execute('''CREATE TABLE IF NOT EXISTS bounce_records(
            id INTEGER PRIMARY KEY,
            draft_id INTEGER NOT NULL REFERENCES outreach_drafts(id),
            event_id TEXT NOT NULL UNIQUE,
            recipient_email TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('hard','soft')),
            provider TEXT NOT NULL,
            occurred_at TEXT NOT NULL,
            recorded_at TEXT NOT NULL)''')
        db.execute('CREATE INDEX IF NOT EXISTS bounces_email_kind ON bounce_records(recipient_email,kind)')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during bounce migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
