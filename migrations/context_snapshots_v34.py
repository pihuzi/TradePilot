"""Audit context fingerprints and evidence references without copying prompts."""

import sqlite3

VERSION = 34


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS context_snapshots(
            id TEXT PRIMARY KEY,
            task_id TEXT,
            company_id INTEGER NOT NULL REFERENCES companies(id),
            operation TEXT NOT NULL,
            context_version TEXT NOT NULL,
            context_hash TEXT NOT NULL,
            context_refs_json TEXT NOT NULL,
            token_estimate INTEGER NOT NULL,
            created_at TEXT NOT NULL)''')
        db.execute('''CREATE INDEX IF NOT EXISTS context_snapshots_company
            ON context_snapshots(company_id,operation,created_at)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during context migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
