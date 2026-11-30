"""S3-24: retain contact source collection time."""

import sqlite3

VERSION = 20


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        columns = {column[1] for column in db.execute('PRAGMA table_info(contacts)')}
        if 'source_collected_at' not in columns:
            db.execute('ALTER TABLE contacts ADD COLUMN source_collected_at TEXT')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during contact source migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
