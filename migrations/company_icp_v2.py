"""S1-02: make company-to-ICP associations explicit and unique."""
import argparse
import sqlite3


VERSION = 2


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS company_icp_matches(
            id INTEGER PRIMARY KEY,
            company_id INTEGER NOT NULL REFERENCES company_master(id),
            icp_id INTEGER NOT NULL REFERENCES icp_profiles(id),
            prospect_id INTEGER NOT NULL UNIQUE REFERENCES companies(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            UNIQUE(company_id,icp_id))''')
        db.execute('''INSERT INTO company_icp_matches(company_id,icp_id,prospect_id,created_at)
            SELECT master_company_id,icp_id,id,created_at FROM companies
            WHERE id NOT IN (SELECT prospect_id FROM company_icp_matches)''')
        if db.execute('''SELECT 1 FROM companies AS c LEFT JOIN company_icp_matches AS m
            ON m.prospect_id=c.id WHERE m.id IS NULL OR m.company_id<>c.master_company_id
            OR m.icp_id<>c.icp_id''').fetchone():
            raise sqlite3.IntegrityError('company ICP association mismatch')
        db.execute('''CREATE TRIGGER IF NOT EXISTS companies_icp_match_insert
            AFTER INSERT ON companies
            BEGIN
                INSERT INTO company_icp_matches(company_id,icp_id,prospect_id,created_at)
                VALUES(NEW.master_company_id,NEW.icp_id,NEW.id,NEW.created_at);
            END''')
        db.execute('''CREATE TRIGGER IF NOT EXISTS companies_icp_match_update
            AFTER UPDATE OF master_company_id,icp_id ON companies
            BEGIN
                UPDATE company_icp_matches SET company_id=NEW.master_company_id,icp_id=NEW.icp_id
                WHERE prospect_id=NEW.id;
            END''')
        db.execute('''CREATE TRIGGER IF NOT EXISTS company_icp_match_validate_insert
            BEFORE INSERT ON company_icp_matches
            WHEN NOT EXISTS(SELECT 1 FROM companies WHERE id=NEW.prospect_id
                AND master_company_id=NEW.company_id AND icp_id=NEW.icp_id)
            BEGIN SELECT RAISE(ABORT, 'company ICP association mismatch'); END''')
        db.execute('''CREATE TRIGGER IF NOT EXISTS company_icp_match_validate_update
            BEFORE UPDATE OF company_id,icp_id,prospect_id ON company_icp_matches
            WHEN NOT EXISTS(SELECT 1 FROM companies WHERE id=NEW.prospect_id
                AND master_company_id=NEW.company_id AND icp_id=NEW.icp_id)
            BEGIN SELECT RAISE(ABORT, 'company ICP association mismatch'); END''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during company ICP migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise


def main():
    parser = argparse.ArgumentParser(description='Migrate TradePilot company ICP matches to S1-02')
    parser.add_argument('--db', required=True)
    args = parser.parse_args()
    import tradepilot
    with tradepilot.connect(args.db) as db:
        print(f'company_icp_matches migration v{VERSION}: {db.execute("SELECT COUNT(*) FROM company_icp_matches").fetchone()[0]} matches')


if __name__ == '__main__':
    main()
