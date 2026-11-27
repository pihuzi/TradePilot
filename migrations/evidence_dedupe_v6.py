"""S1-10: backfill evidence content and source identity keys."""
import sqlite3

from evidence_identity import content_hash, source_url_key


VERSION = 6


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        columns = {column[1] for column in db.execute('PRAGMA table_info(evidence_records)')}
        if 'content_hash' not in columns:
            db.execute('ALTER TABLE evidence_records ADD COLUMN content_hash TEXT')
        if 'source_url_key' not in columns:
            db.execute('ALTER TABLE evidence_records ADD COLUMN source_url_key TEXT')
        for identifier, excerpt, source in db.execute('''SELECT id,excerpt,source_url
            FROM evidence_records WHERE content_hash IS NULL OR source_url_key IS NULL'''):
            db.execute('''UPDATE evidence_records SET content_hash=?,source_url_key=?
                WHERE id=?''', (content_hash(excerpt), source_url_key(source), identifier))
        db.execute('''CREATE INDEX IF NOT EXISTS evidence_by_content_hash
            ON evidence_records(company_id,content_hash)''')
        db.execute('''CREATE INDEX IF NOT EXISTS evidence_by_source_url_key
            ON evidence_records(company_id,source_url_key)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during evidence dedupe migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
