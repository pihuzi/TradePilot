"""Associate a JEV classification with the exact imported reply."""

import sqlite3

VERSION = 36


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        columns = {row[1] for row in db.execute('PRAGMA table_info(jev_evaluations)')}
        if 'reply_id' not in columns:
            db.execute('ALTER TABLE jev_evaluations ADD COLUMN reply_id INTEGER REFERENCES inbound_replies(id)')
        db.execute('CREATE INDEX IF NOT EXISTS jev_evaluations_reply ON jev_evaluations(reply_id)')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during JEV reply migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
