"""S2 discovery provenance for candidates found by multiple providers."""

import sqlite3

VERSION = 15


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS candidate_sources(
            id INTEGER PRIMARY KEY,
            candidate_id INTEGER NOT NULL REFERENCES prospect_candidates(id),
            provider TEXT NOT NULL,
            source_type TEXT NOT NULL,
            source_url TEXT NOT NULL,
            discovery_reason TEXT NOT NULL,
            discovered_at TEXT NOT NULL,
            UNIQUE(candidate_id,provider,source_url))''')
        db.execute('CREATE INDEX IF NOT EXISTS candidate_sources_candidate ON candidate_sources(candidate_id)')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during candidate source migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
