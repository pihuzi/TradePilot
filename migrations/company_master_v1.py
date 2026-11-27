"""S1-01: link ICP-specific prospect rows to a domain-unique company master."""
import argparse
import sqlite3


VERSION = 1


def is_legacy(db):
    columns = {row[1] for row in db.execute('PRAGMA table_info(companies)')}
    return bool(columns) and 'master_company_id' not in columns


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS company_master(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, country TEXT,
            website TEXT NOT NULL, domain TEXT NOT NULL UNIQUE,
            industry TEXT, description TEXT, created_at TEXT NOT NULL)''')
        columns = {row[1] for row in db.execute('PRAGMA table_info(companies)')}
        if 'master_company_id' not in columns:
            db.execute('ALTER TABLE companies ADD COLUMN master_company_id INTEGER REFERENCES company_master(id)')
        db.execute('''INSERT OR IGNORE INTO company_master
            (name,country,website,domain,industry,description,created_at)
            SELECT c.name,c.country,c.website,c.domain,c.industry,c.description,c.created_at
            FROM companies AS c
            WHERE c.id=(SELECT MIN(id) FROM companies WHERE domain=c.domain)''')
        db.execute('''UPDATE companies SET master_company_id=(
            SELECT id FROM company_master WHERE domain=companies.domain)
            WHERE master_company_id IS NULL''')
        if db.execute('SELECT 1 FROM companies WHERE master_company_id IS NULL').fetchone():
            raise sqlite3.IntegrityError('company master migration left unlinked companies')
        if db.execute('''SELECT 1 FROM companies AS c JOIN company_master AS m
            ON m.id=c.master_company_id WHERE c.domain<>m.domain''').fetchone():
            raise sqlite3.IntegrityError('company master domain mismatch')
        db.execute('''CREATE TRIGGER IF NOT EXISTS companies_master_insert
            BEFORE INSERT ON companies
            WHEN NEW.master_company_id IS NULL OR NOT EXISTS(
                SELECT 1 FROM company_master WHERE id=NEW.master_company_id AND domain=NEW.domain)
            BEGIN SELECT RAISE(ABORT, 'invalid company master link'); END''')
        db.execute('''CREATE TRIGGER IF NOT EXISTS companies_master_update
            BEFORE UPDATE OF master_company_id,domain ON companies
            WHEN NEW.master_company_id IS NULL OR NOT EXISTS(
                SELECT 1 FROM company_master WHERE id=NEW.master_company_id AND domain=NEW.domain)
            BEGIN SELECT RAISE(ABORT, 'invalid company master link'); END''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during company master migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise


def main():
    parser = argparse.ArgumentParser(description='Migrate TradePilot companies to S1-01 master data')
    parser.add_argument('--db', required=True)
    args = parser.parse_args()
    import tradepilot
    with tradepilot.connect(args.db) as db:
        print(f'company_master migration v{VERSION}: {db.execute("SELECT COUNT(*) FROM company_master").fetchone()[0]} master companies')


if __name__ == '__main__':
    main()
