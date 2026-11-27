"""Canonical evidence representation shared by CLI and reports."""
from datetime import datetime, timezone
from migrations.evidence_category_v4 import CATEGORIES


def validate_category(category):
    if category not in CATEGORIES:
        raise ValueError('无效证据类别')
    return category


def parse_published_at(value):
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError('发布时间必须是带时区的 ISO 时间戳') from exc
    if parsed.tzinfo is None or 'T' not in value:
        raise ValueError('发布时间必须是带时区的 ISO 时间戳')
    return parsed.astimezone(timezone.utc)


def validate_published_at(value, collected_at):
    if value is None:
        return None
    published = parse_published_at(value)
    if published > datetime.fromisoformat(collected_at):
        raise ValueError('发布时间不能晚于采集时间')
    return value


def freshness_of(record, *, as_of=None, max_age_days=365):
    if max_age_days < 0:
        raise ValueError('证据时效阈值不能为负数')
    published_at = record.get('published_at')
    if not published_at:
        return {'freshness_status': 'unknown', 'evidence_age_days': None}
    try:
        published = parse_published_at(published_at)
    except ValueError:
        return {'freshness_status': 'unknown', 'evidence_age_days': None}
    current = as_of or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError('as_of 必须包含时区')
    age = (current.astimezone(timezone.utc) - published).days
    if age < 0:
        return {'freshness_status': 'unknown', 'evidence_age_days': None}
    return {'freshness_status': 'stale' if age > max_age_days else 'current',
            'evidence_age_days': age}


def evidence_record(db_row):
    record = dict(db_row)
    record['evidence_id'] = record['id']
    record['evidence_content'] = record['excerpt']
    record['evidence_status'] = record['status']
    record['verification_status'] = record['verification']
    record.update(freshness_of(record))
    return record
