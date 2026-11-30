"""Deterministic, bounded ICP search query construction."""

from itertools import product


def _terms(value, field):
    if not isinstance(value, list) or not value or any(
            not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError(f'{field} must be a nonempty string array')
    return list(dict.fromkeys(item.strip() for item in value))


def build_search_queries(profile: dict, max_queries=20) -> list[str]:
    """Combine ICP dimensions without unbounded search expansion."""
    if not isinstance(profile, dict):
        raise ValueError('ICP profile must be an object')
    name = profile.get('product')
    if not isinstance(name, str) or not name.strip():
        raise ValueError('product must be nonempty text')
    if not isinstance(max_queries, int) or isinstance(max_queries, bool) or not 1 <= max_queries <= 50:
        raise ValueError('max_queries must be between 1 and 50')
    countries = _terms(profile.get('countries'), 'countries')
    industries = _terms(profile.get('industries'), 'industries')
    company_types = _terms(profile.get('company_types', ['manufacturer']), 'company_types')
    queries = []
    for country, industry, company_type in product(countries, industries, company_types):
        terms = (name.strip(), country, industry, company_type)
        queries.append(' '.join('"' + term.replace('"', '') + '"' for term in terms) + ' company')
        if len(queries) == max_queries:
            break
    return queries
