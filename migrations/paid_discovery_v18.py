"""S3-05: scoped approval and spend for paid discovery adapters."""

import sqlite3

VERSION = 18


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS paid_discovery_authorizations(
            id INTEGER PRIMARY KEY,
            icp_id INTEGER NOT NULL REFERENCES icp_profiles(id),
            provider TEXT NOT NULL,
            budget REAL NOT NULL CHECK(budget >= 0),
            spent REAL NOT NULL DEFAULT 0 CHECK(spent >= 0),
            currency TEXT NOT NULL DEFAULT 'USD',
            reviewer TEXT NOT NULL,
            created_at TEXT NOT NULL)''')
        db.execute('''CREATE INDEX IF NOT EXISTS paid_discovery_by_icp_provider
            ON paid_discovery_authorizations(icp_id,provider)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during paid discovery migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
