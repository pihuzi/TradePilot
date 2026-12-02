"""Persist route choices without copying model input or provider secrets."""

import sqlite3

VERSION = 39


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS model_route_decisions(
            id TEXT PRIMARY KEY, task_id TEXT, company_id INTEGER REFERENCES companies(id),
            operation TEXT NOT NULL, policy_version TEXT NOT NULL, engine TEXT NOT NULL,
            action TEXT NOT NULL, reason TEXT, status TEXT NOT NULL,
            created_at TEXT NOT NULL)''')
        db.execute('CREATE INDEX IF NOT EXISTS model_routes_task ON model_route_decisions(task_id,created_at)')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during model route migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
