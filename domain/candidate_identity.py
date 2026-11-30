"""Normalize cross-Provider candidate identity and source fields."""

from domain.common import url
from domain.company_identity import normalize_country, normalize_domain, normalize_name

COUNTRY_CODES = {
    'germany': 'DE', 'de': 'DE',
    'france': 'FR', 'fr': 'FR',
    'united states': 'US', 'usa': 'US', 'us': 'US',
    'united kingdom': 'GB', 'uk': 'GB', 'gb': 'GB',
    'canada': 'CA', 'ca': 'CA',
}


def country_key(value) -> str | None:
    normalized = normalize_country(value)
    if normalized is None:
        return None
    return COUNTRY_CODES.get(normalized.casefold(), normalized.casefold())


def normalize_candidate(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ValueError('Candidate must be an object')
    name = normalize_name(raw.get('name'))
    source_type = raw.get('source_type')
    if not isinstance(source_type, str) or not source_type.strip():
        raise ValueError('source_type is required')
    source = raw.get('source_url')
    if not isinstance(source, str):
        raise ValueError('source_url is required')
    source = url(source.strip())
    reason = raw.get('discovery_reason')
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError('discovery_reason is required')
    website = raw.get('website')
    if website is not None:
        if not isinstance(website, str):
            raise ValueError('website must be a URL')
        website = url(website.strip())
    country = normalize_country(raw.get('country'))
    return {'name': name, 'website': website,
            'domain': normalize_domain(website) if website else None,
            'country': country, 'industry': raw.get('industry'),
            'source_type': source_type.strip(), 'source_url': source,
            'discovery_reason': reason.strip(), 'raw': dict(raw)}
