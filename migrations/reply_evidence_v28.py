"""S4-12: preserve raw reply and outbound send task association."""

import sqlite3

VERSION = 28


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        columns = {column[1] for column in db.execute('PRAGMA table_info(inbound_replies)')}
        if 'raw_message' not in columns:
            db.execute('ALTER TABLE inbound_replies ADD COLUMN raw_message TEXT')
        if 'send_task_id' not in columns:
            db.execute('ALTER TABLE inbound_replies ADD COLUMN send_task_id TEXT REFERENCES send_tasks(task_id)')
        if 'association_method' not in columns:
            db.execute('ALTER TABLE inbound_replies ADD COLUMN association_method TEXT')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during reply evidence migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
