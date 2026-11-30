"""S3-04: typed public signals attached to unverified candidates."""

import sqlite3

VERSION = 17


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS candidate_signals(
            id INTEGER PRIMARY KEY,
            candidate_id INTEGER NOT NULL REFERENCES prospect_candidates(id),
            signal_type TEXT NOT NULL CHECK(signal_type IN
                ('hiring','expansion','procurement_notice','product_change')),
            signal_text TEXT NOT NULL,
            source_url TEXT NOT NULL,
            observed_at TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            UNIQUE(candidate_id,signal_type,source_url))''')
        db.execute('CREATE INDEX IF NOT EXISTS candidate_signals_candidate ON candidate_signals(candidate_id)')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during candidate signal migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
