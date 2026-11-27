"""Read-only comparison of a pre-migration SQLite snapshot and V2 database."""
import argparse
import json
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

from company_identity import normalize_domain


def quoted(identifier):
    return '"' + identifier.replace('"', '""') + '"'


def tables(db):
    return {row[0] for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}


def columns(db, table):
    return [row[1] for row in db.execute(f'PRAGMA table_info({quoted(table)})')]


def compare_table(before, after, table):
    name = quoted(table)
    old_columns = columns(before, table)
    old_count = before.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0]
    if table not in tables(after) or not set(old_columns) <= set(columns(after, table)):
        return {'before': old_count, 'after': None, 'identical': False}
    new_count = after.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0]
    projection = ','.join(quoted(column) for column in old_columns)
    ordering = quoted('id') if 'id' in old_columns else 'rowid'
    old_rows = before.execute(f'SELECT {projection} FROM {name} ORDER BY {ordering}')
    new_rows = after.execute(f'SELECT {projection} FROM {name} ORDER BY {ordering}')
    identical = old_count == new_count
    if identical:
        while True:
            old_row, new_row = old_rows.fetchone(), new_rows.fetchone()
            if old_row is None:
                break
            if old_row != new_row:
                identical = False
                break
    return {'before': old_count, 'after': new_count, 'identical': identical}


def verify(before_path, after_path):
    before_uri = Path(before_path).resolve().as_uri() + '?mode=ro'
    after_uri = Path(after_path).resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(before_uri, uri=True)) as before, closing(sqlite3.connect(after_uri, uri=True)) as after:
        checked = {name: compare_table(before, after, name) for name in sorted(tables(before))}
        after_tables = tables(after)
        required = {'companies', 'company_master', 'company_icp_matches', 'prospect_candidates'}
        if required <= after_tables:
            unlinked = after.execute('''SELECT COUNT(*) FROM companies AS c
                LEFT JOIN company_master AS m ON m.id=c.master_company_id
                WHERE m.id IS NULL OR m.domain<>c.domain''').fetchone()[0]
            mismatched = after.execute('''SELECT COUNT(*) FROM companies AS c
                LEFT JOIN company_icp_matches AS m ON m.prospect_id=c.id
                WHERE m.id IS NULL OR m.company_id<>c.master_company_id OR m.icp_id<>c.icp_id''').fetchone()[0]
            mismatched += after.execute('''SELECT COUNT(*) FROM company_icp_matches AS m
                LEFT JOIN companies AS c ON c.id=m.prospect_id WHERE c.id IS NULL''').fetchone()[0]
            master_count = after.execute('SELECT COUNT(*) FROM company_master').fetchone()[0]
            match_count = after.execute('SELECT COUNT(*) FROM company_icp_matches').fetchone()[0]
            expected_masters = after.execute('SELECT COUNT(DISTINCT domain) FROM companies').fetchone()[0]
            normalized = Counter()
            invalid_domains = 0
            for (domain,) in after.execute('SELECT domain FROM company_master'):
                try:
                    normalized[normalize_domain('https://' + domain)] += 1
                except ValueError:
                    invalid_domains += 1
            alias_groups = sum(count > 1 for count in normalized.values())
        else:
            unlinked = mismatched = master_count = match_count = expected_masters = None
            invalid_domains = alias_groups = None
        violations = len(after.execute('PRAGMA foreign_key_check').fetchall())
        version = after.execute('PRAGMA user_version').fetchone()[0]
        ok = (required <= after_tables and version >= 3 and
              all(item['identical'] for item in checked.values()) and
              unlinked == 0 and mismatched == 0 and violations == 0 and
              master_count == expected_masters and match_count == checked['companies']['after'] and
              invalid_domains == 0 and alias_groups == 0)
        return {'ok': ok, 'user_version': version, 'tables': checked,
                'company_master_count': master_count, 'company_icp_match_count': match_count,
                'unlinked_companies': unlinked, 'mismatched_matches': mismatched,
                'foreign_key_violations': violations,
                'normalized_domain_alias_groups': alias_groups,
                'invalid_master_domains': invalid_domains}


def main():
    parser = argparse.ArgumentParser(description='Compare a legacy TradePilot backup with its migrated database')
    parser.add_argument('--before', required=True)
    parser.add_argument('--after', required=True)
    args = parser.parse_args()
    result = verify(args.before, args.after)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
