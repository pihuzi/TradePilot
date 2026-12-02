"""Persist structured JEV decisions for review and version-aware reuse."""

import sqlite3

VERSION = 35


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS jev_evaluations(
            id TEXT PRIMARY KEY,
            task_id TEXT,
            company_id INTEGER NOT NULL REFERENCES companies(id),
            operation TEXT NOT NULL,
            template_id TEXT NOT NULL,
            template_version TEXT NOT NULL,
            requested_model TEXT NOT NULL,
            model_version TEXT NOT NULL,
            state_hash TEXT NOT NULL,
            rule_version TEXT NOT NULL,
            answers_json TEXT NOT NULL,
            usage_json TEXT,
            status TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL)''')
        db.execute('''CREATE INDEX IF NOT EXISTS jev_evaluations_cache
            ON jev_evaluations(company_id,operation,template_version,requested_model,state_hash)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during JEV evaluation migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
