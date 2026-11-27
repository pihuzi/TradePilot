"""S1-09: connect evidence to explicit ICP conditions."""
import sqlite3


VERSION = 5


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS evidence_icp_criteria(
            id INTEGER PRIMARY KEY,
            evidence_id INTEGER NOT NULL REFERENCES evidence_records(id) ON DELETE CASCADE,
            icp_id INTEGER NOT NULL REFERENCES icp_profiles(id),
            criterion_key TEXT NOT NULL,
            criterion_value TEXT NOT NULL,
            UNIQUE(evidence_id,icp_id,criterion_key,criterion_value))''')
        db.execute('''CREATE INDEX IF NOT EXISTS evidence_criteria_by_icp
            ON evidence_icp_criteria(icp_id,criterion_key,criterion_value)''')
        db.execute('''CREATE TRIGGER IF NOT EXISTS evidence_criteria_validate_insert
            BEFORE INSERT ON evidence_icp_criteria
            WHEN NOT EXISTS(SELECT 1 FROM evidence_records AS e
                JOIN companies AS c ON c.id=e.company_id
                WHERE e.id=NEW.evidence_id AND c.icp_id=NEW.icp_id)
            BEGIN SELECT RAISE(ABORT, 'evidence ICP mismatch'); END''')
        db.execute('''CREATE TRIGGER IF NOT EXISTS evidence_criteria_validate_update
            BEFORE UPDATE OF evidence_id,icp_id ON evidence_icp_criteria
            WHEN NOT EXISTS(SELECT 1 FROM evidence_records AS e
                JOIN companies AS c ON c.id=e.company_id
                WHERE e.id=NEW.evidence_id AND c.icp_id=NEW.icp_id)
            BEGIN SELECT RAISE(ABORT, 'evidence ICP mismatch'); END''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during evidence criteria migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
