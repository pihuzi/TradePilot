"""S4-03: bind human approval to reviewed message content."""

import sqlite3

VERSION = 23


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        columns = {column[1] for column in db.execute('PRAGMA table_info(outreach_drafts)')}
        if 'approved_content_hash' not in columns:
            db.execute('ALTER TABLE outreach_drafts ADD COLUMN approved_content_hash TEXT')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during outreach approval migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
