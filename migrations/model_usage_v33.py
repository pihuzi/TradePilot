"""Store minimal model telemetry without prompts or credentials."""

import sqlite3

VERSION = 33


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS llm_usage(
            id TEXT PRIMARY KEY,
            task_id TEXT,
            company_id INTEGER REFERENCES companies(id),
            skill_name TEXT NOT NULL,
            operation TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT,
            model_version TEXT,
            input_tokens INTEGER CHECK(input_tokens IS NULL OR input_tokens>=0),
            output_tokens INTEGER CHECK(output_tokens IS NULL OR output_tokens>=0),
            cached_tokens INTEGER CHECK(cached_tokens IS NULL OR cached_tokens>=0),
            estimated_cost REAL CHECK(estimated_cost IS NULL OR estimated_cost>=0),
            latency_ms INTEGER NOT NULL CHECK(latency_ms>=0),
            status TEXT NOT NULL CHECK(status IN ('completed','failed')),
            error_code TEXT,
            created_at TEXT NOT NULL)''')
        db.execute('CREATE INDEX IF NOT EXISTS llm_usage_task ON llm_usage(task_id,created_at)')
        db.execute('CREATE INDEX IF NOT EXISTS llm_usage_company ON llm_usage(company_id,created_at)')
        db.execute('CREATE INDEX IF NOT EXISTS llm_usage_skill ON llm_usage(skill_name,created_at)')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during model usage migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
