"""Include Provider identity in JEV cache keys; legacy rows remain untrusted."""

import sqlite3

VERSION = 37


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        columns = {row[1] for row in db.execute('PRAGMA table_info(jev_evaluations)')}
        if 'provider' not in columns:
            db.execute('ALTER TABLE jev_evaluations ADD COLUMN provider TEXT')
        db.execute('''CREATE INDEX IF NOT EXISTS jev_evaluations_provider_cache
            ON jev_evaluations(provider,company_id,operation,template_id,template_version,
                               requested_model,model_version,state_hash,rule_version,expires_at)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during JEV Provider migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
