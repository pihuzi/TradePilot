"""S3-25: explicit external email delivery check records."""

import sqlite3

VERSION = 21


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS contact_email_checks(
            id INTEGER PRIMARY KEY,
            contact_id INTEGER NOT NULL REFERENCES contacts(id),
            email TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN
                ('deliverable','undeliverable','risky','unknown')),
            source TEXT NOT NULL, reviewer TEXT NOT NULL,
            checked_at TEXT NOT NULL)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during email check migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
