"""S4-07: durable email and company suppression entries."""

import sqlite3

VERSION = 26


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS suppression_entries(
            id INTEGER PRIMARY KEY,
            scope TEXT NOT NULL CHECK(scope IN ('email','company')),
            key TEXT NOT NULL,
            reason TEXT NOT NULL,
            source_ref TEXT,
            created_at TEXT NOT NULL,
            UNIQUE(scope,key))''')
        db.execute('''INSERT OR IGNORE INTO suppression_entries
            (scope,key,reason,source_ref,created_at)
            SELECT 'email',lower(email),'legacy_do_not_contact','contact:'||id,
                   COALESCE(source_collected_at,'1970-01-01T00:00:00Z')
            FROM contacts WHERE do_not_contact=1 AND email IS NOT NULL''')
        db.execute('''INSERT OR IGNORE INTO suppression_entries
            (scope,key,reason,source_ref,created_at)
            SELECT 'company',CAST(company_id AS TEXT),'unsubscribe',
                   'conversion_event:'||id,created_at
            FROM conversion_events WHERE event='unsubscribe' ''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during suppression migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
