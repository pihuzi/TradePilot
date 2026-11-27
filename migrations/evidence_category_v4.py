"""S1-07: classify evidence separately from its source type."""
import sqlite3


VERSION = 4
CATEGORIES = ('product', 'industry', 'process', 'equipment', 'procurement',
              'hiring', 'trade', 'other')


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        columns = {column[1] for column in db.execute('PRAGMA table_info(evidence_records)')}
        if 'evidence_category' not in columns:
            db.execute('''ALTER TABLE evidence_records ADD COLUMN evidence_category
                TEXT NOT NULL DEFAULT 'other' CHECK(evidence_category IN
                ('product','industry','process','equipment','procurement','hiring','trade','other'))''')
        db.execute('''CREATE INDEX IF NOT EXISTS evidence_company_category
            ON evidence_records(company_id,evidence_category)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during evidence category migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
