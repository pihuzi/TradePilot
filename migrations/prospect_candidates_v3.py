"""S1-04: persist unverified prospect leads separately from companies."""
import argparse
import sqlite3


VERSION = 3


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS prospect_candidates(
            id INTEGER PRIMARY KEY,
            icp_id INTEGER NOT NULL REFERENCES icp_profiles(id),
            name TEXT NOT NULL,
            website TEXT,
            country TEXT,
            industry TEXT,
            source_url TEXT NOT NULL,
            source_excerpt TEXT,
            status TEXT NOT NULL DEFAULT 'unverified'
                CHECK(status IN ('unverified','promoted')),
            promoted_company_id INTEGER REFERENCES companies(id),
            reviewer TEXT,
            created_at TEXT NOT NULL,
            reviewed_at TEXT,
            CHECK((status='unverified' AND promoted_company_id IS NULL
                    AND reviewer IS NULL AND reviewed_at IS NULL)
                OR (status='promoted' AND promoted_company_id IS NOT NULL
                    AND reviewer IS NOT NULL AND reviewed_at IS NOT NULL)),
            UNIQUE(icp_id,name,source_url))''')
        db.execute('''CREATE INDEX IF NOT EXISTS prospect_candidates_icp_status
            ON prospect_candidates(icp_id,status)''')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise sqlite3.IntegrityError('foreign key check failed during candidate migration')
        if db.execute('PRAGMA user_version').fetchone()[0] < VERSION:
            db.execute(f'PRAGMA user_version={VERSION}')
        db.commit()
    except Exception:
        db.rollback()
        raise


def main():
    parser = argparse.ArgumentParser(description='Migrate TradePilot prospect candidates to S1-04')
    parser.add_argument('--db', required=True)
    args = parser.parse_args()
    import tradepilot
    with tradepilot.connect(args.db) as db:
        print(f'prospect_candidates migration v{VERSION}: {db.execute("SELECT COUNT(*) FROM prospect_candidates").fetchone()[0]} candidates')


if __name__ == '__main__':
    main()
