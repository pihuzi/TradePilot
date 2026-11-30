"""Tie structured company profile items to exact, unverified evidence."""

from domain.common import url
from services.core import add_evidence

CATEGORIES = {'products': 'product', 'services': 'other',
              'processes': 'process', 'equipment': 'equipment',
              'industries': 'industry'}


def record_profile_evidence(db, company_id: int, profile: dict) -> list[dict]:
    links = []
    for field, category in CATEGORIES.items():
        for item in profile.get(field, []):
            if not isinstance(item, dict) or item.get('status') != 'observed_unverified':
                raise ValueError('Profile item must be observed and unverified')
            value, excerpt = item.get('value'), item.get('excerpt')
            if not isinstance(value, str) or not value.strip():
                raise ValueError('Profile item value is required')
            if not isinstance(excerpt, str) or value not in excerpt:
                raise ValueError('Profile item requires exact supporting excerpt')
            source = item.get('source_url')
            if not isinstance(source, str):
                raise ValueError('Profile item source URL is required')
            source = url(source)
            with db:
                evidence = add_evidence(db, company_id, {
                    'claim': f'官网列示 {field} 条目：{value}', 'excerpt': excerpt,
                    'source_url': source, 'source_type': 'official_website',
                    'evidence_category': category, 'status': 'observed',
                    'confidence': 'low'})
            links.append({'field': field, 'value': value,
                          'evidence_id': evidence['evidence_id'],
                          'source_url': evidence['source_url']})
    return links
