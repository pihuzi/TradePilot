"""Canonical evidence representation shared by CLI and reports."""
import json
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


def validate_criteria(db, company_id, criteria):
    if not isinstance(criteria, list):
        raise ValueError('related_icp_criteria 必须是数组')
    if not criteria:
        return []
    company = db.execute('''SELECT c.icp_id,p.data FROM companies AS c
        JOIN icp_profiles AS p ON p.id=c.icp_id WHERE c.id=?''', (company_id,)).fetchone()
    if company is None:
        raise ValueError('企业不存在')
    profile = json.loads(company['data'])
    result = []
    for criterion in criteria:
        if not isinstance(criterion, dict) or set(criterion) != {'key', 'value'}:
            raise ValueError('ICP 条件需要 key 和 value')
        key, value = criterion['key'], criterion['value']
        if key not in ('product', 'application', 'countries', 'industries', 'roles', 'company_types') or not isinstance(value, str) or not value.strip():
            raise ValueError('无效 ICP 条件')
        allowed = profile.get(key, ['manufacturer'] if key == 'company_types' else None)
        allowed_values = allowed if isinstance(allowed, list) else [allowed]
        if value.casefold() not in [candidate.casefold() for candidate in allowed_values if isinstance(candidate, str)]:
            raise ValueError('ICP 中不存在该匹配条件')
        result.append((company['icp_id'], key, value))
    return result


def evidence_record(db_row, db=None):
    record = dict(db_row)
    record['evidence_id'] = record['id']
    record['evidence_content'] = record['excerpt']
    record['evidence_status'] = record['status']
    record['verification_status'] = record['verification']
    record.update(freshness_of(record))
    record['related_icp_criteria'] = ([{'key': link['criterion_key'],
        'value': link['criterion_value']} for link in db.execute('''SELECT criterion_key,criterion_value
        FROM evidence_icp_criteria WHERE evidence_id=? ORDER BY id''', (record['id'],))]
        if db is not None else [])
    return record
