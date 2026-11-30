"""S2-04: preserve the declared version of each Skill execution."""

import sqlite3

VERSION = 14


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        columns = {row[1] for row in db.execute('PRAGMA table_info(skill_runs)')}
        if 'skill_version' not in columns:
            db.execute("ALTER TABLE skill_runs ADD COLUMN skill_version TEXT NOT NULL DEFAULT '0.0.0'")
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during skill version migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
