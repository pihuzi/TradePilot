"""S4-06: persist the global send stop switch."""

import sqlite3

VERSION = 25


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS send_control(
            id INTEGER PRIMARY KEY CHECK(id=1),
            stopped INTEGER NOT NULL CHECK(stopped IN (0,1)),
            reviewer TEXT,
            updated_at TEXT NOT NULL)''')
        db.execute("INSERT OR IGNORE INTO send_control(id,stopped,updated_at) VALUES(1,0,'1970-01-01T00:00:00Z')")
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during send control migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
