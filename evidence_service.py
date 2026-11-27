"""Canonical evidence representation shared by CLI and reports."""


def evidence_record(db_row):
    record = dict(db_row)
    record['evidence_id'] = record['id']
    record['evidence_content'] = record['excerpt']
    record['evidence_status'] = record['status']
    record['verification_status'] = record['verification']
    return record
