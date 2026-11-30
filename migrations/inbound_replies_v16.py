"""S2-10: imported customer replies and classification audit trail."""

import sqlite3

VERSION = 16


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS inbound_replies(
            id INTEGER PRIMARY KEY,
            company_id INTEGER NOT NULL REFERENCES companies(id),
            contact_id INTEGER NOT NULL REFERENCES contacts(id),
            message_id TEXT NOT NULL UNIQUE,
            source_provider TEXT NOT NULL,
            from_email TEXT NOT NULL,
            subject TEXT NOT NULL,
            body TEXT NOT NULL,
            category TEXT NOT NULL,
            received_at TEXT NOT NULL,
            imported_at TEXT NOT NULL)''')
        db.execute('CREATE INDEX IF NOT EXISTS inbound_replies_company ON inbound_replies(company_id,received_at)')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during reply migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
