"""S4-16: structured opportunities linked to inbound replies."""

import sqlite3

VERSION = 32


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS opportunities(
            id INTEGER PRIMARY KEY,
            company_id INTEGER NOT NULL REFERENCES companies(id),
            reply_id INTEGER NOT NULL REFERENCES inbound_replies(id),
            owner TEXT NOT NULL,
            title TEXT NOT NULL,
            stage TEXT NOT NULL CHECK(stage IN
                ('new','discovery','proposal','won','lost')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL)''')
        db.execute('''CREATE TABLE IF NOT EXISTS opportunity_events(
            id INTEGER PRIMARY KEY,
            opportunity_id INTEGER NOT NULL REFERENCES opportunities(id),
            stage TEXT NOT NULL,
            reviewer TEXT NOT NULL,
            note TEXT,
            created_at TEXT NOT NULL)''')
        db.execute('CREATE INDEX IF NOT EXISTS opportunities_company ON opportunities(company_id,stage)')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during opportunity migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
