"""Allow global (market/chat) JEV advice without inventing a company reference."""
import sqlite3

VERSION = 38


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('DROP INDEX IF EXISTS jev_evaluations_provider_cache')
        db.execute('DROP INDEX IF EXISTS jev_evaluations_reply')
        db.execute('DROP INDEX IF EXISTS jev_evaluations_cache')
        db.execute('ALTER TABLE jev_evaluations RENAME TO jev_evaluations_previous')
        db.execute('''CREATE TABLE jev_evaluations(
            id TEXT PRIMARY KEY,
            task_id TEXT,
            company_id INTEGER REFERENCES companies(id),
            operation TEXT NOT NULL,
            template_id TEXT NOT NULL,
            template_version TEXT NOT NULL,
            requested_model TEXT NOT NULL,
            model_version TEXT NOT NULL,
            state_hash TEXT NOT NULL,
            rule_version TEXT NOT NULL,
            answers_json TEXT NOT NULL,
            usage_json TEXT,
            status TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            reply_id INTEGER REFERENCES inbound_replies(id),
            provider TEXT
        )''')
        cols = ('id','task_id','company_id','operation','template_id','template_version',
                'requested_model','model_version','state_hash','rule_version','answers_json',
                'usage_json','status','expires_at','created_at','reply_id','provider')
        names = ','.join(cols)
        db.execute(f'INSERT INTO jev_evaluations({names}) SELECT {names} FROM jev_evaluations_previous')
        db.execute('DROP TABLE jev_evaluations_previous')
        db.execute('''CREATE INDEX jev_evaluations_provider_cache
            ON jev_evaluations(provider,company_id,operation,template_id,template_version,
                               requested_model,model_version,state_hash,rule_version,expires_at)''')
        db.execute('CREATE INDEX jev_evaluations_reply ON jev_evaluations(reply_id)')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during JEV global review migration')
        db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise
