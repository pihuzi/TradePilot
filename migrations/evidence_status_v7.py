"""S1-11: allow distinct evidence states at the same source location."""
import sqlite3


VERSION = 7


def migrate(db):
    if db.execute('PRAGMA user_version').fetchone()[0] >= VERSION:
        return
    db.execute('PRAGMA foreign_keys=OFF')
    try:
        db.execute('BEGIN IMMEDIATE')
        db.execute('''CREATE TABLE evidence_records_v7(
            id INTEGER PRIMARY KEY,
            company_id INTEGER NOT NULL REFERENCES companies(id),
            claim TEXT NOT NULL,
            excerpt TEXT NOT NULL,
            source_url TEXT NOT NULL,
            source_type TEXT NOT NULL,
            published_at TEXT,
            collected_at TEXT NOT NULL,
            status TEXT NOT NULL,
            confidence TEXT NOT NULL,
            verification TEXT NOT NULL,
            evidence_category TEXT NOT NULL DEFAULT 'other' CHECK(evidence_category IN
                ('product','industry','process','equipment','procurement','hiring','trade','other')),
            content_hash TEXT,
            source_url_key TEXT,
            UNIQUE(company_id,source_url,excerpt,status,source_type,evidence_category))''')
        columns = ('id,company_id,claim,excerpt,source_url,source_type,published_at,'
                   'collected_at,status,confidence,verification,evidence_category,'
                   'content_hash,source_url_key')
        db.execute(f'INSERT INTO evidence_records_v7({columns}) SELECT {columns} FROM evidence_records')
        db.execute('DROP TRIGGER evidence_criteria_validate_insert')
        db.execute('DROP TRIGGER evidence_criteria_validate_update')
        db.execute('DROP TABLE evidence_records')
        db.execute('ALTER TABLE evidence_records_v7 RENAME TO evidence_records')
        db.execute('''CREATE INDEX evidence_company_category
            ON evidence_records(company_id,evidence_category)''')
        db.execute('''CREATE INDEX evidence_by_content_hash
            ON evidence_records(company_id,content_hash)''')
        db.execute('''CREATE INDEX evidence_by_source_url_key
            ON evidence_records(company_id,source_url_key)''')
        db.execute('''CREATE TRIGGER evidence_criteria_validate_insert
            BEFORE INSERT ON evidence_icp_criteria
            WHEN NOT EXISTS(SELECT 1 FROM evidence_records AS e
                JOIN companies AS c ON c.id=e.company_id
                WHERE e.id=NEW.evidence_id AND c.icp_id=NEW.icp_id)
            BEGIN SELECT RAISE(ABORT, 'evidence ICP mismatch'); END''')
        db.execute('''CREATE TRIGGER evidence_criteria_validate_update
            BEFORE UPDATE OF evidence_id,icp_id ON evidence_icp_criteria
            WHEN NOT EXISTS(SELECT 1 FROM evidence_records AS e
                JOIN companies AS c ON c.id=e.company_id
                WHERE e.id=NEW.evidence_id AND c.icp_id=NEW.icp_id)
            BEGIN SELECT RAISE(ABORT, 'evidence ICP mismatch'); END''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during evidence status migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.execute('PRAGMA foreign_keys=ON')
