"""S4-13: link human follow-up actions to source replies."""

import sqlite3

VERSION = 29


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        columns = {column[1] for column in db.execute('PRAGMA table_info(followup_tasks)')}
        if 'reply_id' not in columns:
            db.execute('ALTER TABLE followup_tasks ADD COLUMN reply_id INTEGER REFERENCES inbound_replies(id)')
        if 'action_type' not in columns:
            db.execute('ALTER TABLE followup_tasks ADD COLUMN action_type TEXT')
        db.execute('CREATE INDEX IF NOT EXISTS followup_company_status ON followup_tasks(company_id,status)')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during follow-up migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
