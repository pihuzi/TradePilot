"""S1-13: link individual Skill executions to business tasks."""
import sqlite3


VERSION = 9


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS skill_runs(
            skill_run_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL REFERENCES task_runs(task_id),
            skill_name TEXT NOT NULL,
            input_json TEXT NOT NULL,
            output_json TEXT,
            status TEXT NOT NULL CHECK(status IN ('running','completed','failed')),
            created_at TEXT NOT NULL,
            finished_at TEXT)''')
        db.execute('''CREATE INDEX IF NOT EXISTS skill_runs_by_task
            ON skill_runs(task_id,created_at)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during skill runs migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
