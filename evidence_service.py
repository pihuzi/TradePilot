"""Canonical evidence representation shared by CLI and reports."""
from migrations.evidence_category_v4 import CATEGORIES


def validate_category(category):
    if category not in CATEGORIES:
        raise ValueError('无效证据类别')
    return category


def evidence_record(db_row):
    record = dict(db_row)
    record['evidence_id'] = record['id']
    record['evidence_content'] = record['excerpt']
    record['evidence_status'] = record['status']
    record['verification_status'] = record['verification']
    return record
