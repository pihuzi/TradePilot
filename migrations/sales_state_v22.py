"""S4-01: durable sales lifecycle shared by business Skills."""

import sqlite3

VERSION = 22


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS sales_journeys(
            draft_id INTEGER PRIMARY KEY REFERENCES outreach_drafts(id),
            company_id INTEGER NOT NULL REFERENCES companies(id),
            contact_id INTEGER NOT NULL REFERENCES contacts(id),
            status TEXT NOT NULL,
            updated_at TEXT NOT NULL)''')
        db.execute('''CREATE TABLE IF NOT EXISTS sales_journey_events(
            id INTEGER PRIMARY KEY,
            draft_id INTEGER NOT NULL REFERENCES outreach_drafts(id),
            status TEXT NOT NULL,
            reason TEXT,
            created_at TEXT NOT NULL)''')
        for draft in db.execute('''SELECT id,company_id,contact_id,status,created_at
            FROM outreach_drafts WHERE id NOT IN (SELECT draft_id FROM sales_journeys)'''):
            status = {'pending': 'pending_approval', 'approved': 'approved',
                      'sent': 'sent'}.get(draft['status'], draft['status'])
            db.execute('''INSERT INTO sales_journeys
                (draft_id,company_id,contact_id,status,updated_at) VALUES(?,?,?,?,?)''',
                (draft['id'], draft['company_id'], draft['contact_id'], status,
                 draft['created_at']))
            db.execute('''INSERT INTO sales_journey_events(draft_id,status,reason,created_at)
                VALUES(?,?,?,?)''', (draft['id'], status, 'legacy_snapshot',
                                    draft['created_at']))
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during sales state migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
