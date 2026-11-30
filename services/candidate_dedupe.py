"""Conservative candidate identity resolution within one ICP."""

from domain.candidate_identity import country_key
from domain.company_identity import normalize_domain
from services.core import candidate_add


def _domain(website):
    if not website:
        return None
    try:
        return normalize_domain(website)
    except ValueError:
        return None


def resolve_candidate(db, icp_id: int, candidate: dict) -> int:
    """Match domain first; use name and country only when unambiguous."""
    rows = db.execute('''SELECT id,name,country,website FROM prospect_candidates
        WHERE icp_id=? ORDER BY id''', (icp_id,)).fetchall()
    target_domain = candidate.get('domain')
    target_name = candidate['name'].casefold()
    target_country = country_key(candidate.get('country'))
    if target_domain:
        domain_matches = [row for row in rows if _domain(row['website']) == target_domain]
        if domain_matches:
            return domain_matches[0]['id']
    name_matches = [row for row in rows if row['name'].casefold() == target_name
                    and target_country is not None and country_key(row['country']) == target_country]
    if len(name_matches) == 1:
        match = name_matches[0]
        known_domain = _domain(match['website'])
        if not target_domain or known_domain is None:
            if target_domain and known_domain is None:
                with db:
                    db.execute('''UPDATE prospect_candidates SET website=?
                        WHERE id=? AND website IS NULL''', (candidate['website'], match['id']))
            return match['id']
    result = candidate_add(db, icp_id, {'name': candidate['name'],
        'country': candidate.get('country'), 'website': candidate.get('website'),
        'source_url': candidate['source_url'],
        'source_excerpt': candidate['discovery_reason'],
        'industry': candidate.get('industry')})
    return result['candidate_id']
