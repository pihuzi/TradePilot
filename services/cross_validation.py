"""Review support, contradiction and unknown evidence by independent source."""

from domain.company_identity import normalize_domain


def cross_validate_claim(db, company_id: int, claim: str) -> dict:
    if not isinstance(claim, str) or not claim.strip():
        raise ValueError('claim is required')
    if db.execute('SELECT 1 FROM companies WHERE id=?', (company_id,)).fetchone() is None:
        raise ValueError('Company does not exist')
    matching = [row for row in db.execute('''SELECT id,claim,source_url,status,verification
        FROM evidence_records WHERE company_id=? ORDER BY id''', (company_id,))
        if row['claim'].strip().casefold() == claim.strip().casefold()]
    supporting = [row['id'] for row in matching if row['status'] == 'observed']
    contradicting = [row['id'] for row in matching if row['status'] == 'contradicted']
    unknown = [row['id'] for row in matching if row['status'] in ('unknown', 'inferred')]
    verified_sources = {normalize_domain(row['source_url']) for row in matching
                        if row['status'] == 'observed' and row['verification'] == 'verified'}
    if contradicting:
        decision = 'conflicted_pending_review'
    elif len(verified_sources) >= 2:
        decision = 'corroborated'
    elif supporting and verified_sources:
        decision = 'needs_independent_source'
    elif supporting:
        decision = 'pending_verification'
    else:
        decision = 'unknown'
    return {'company_id': company_id, 'claim': claim.strip(), 'decision': decision,
            'supporting_evidence_ids': supporting,
            'contradicting_evidence_ids': contradicting,
            'unknown_evidence_ids': unknown,
            'independent_verified_sources': len(verified_sources),
            'note': '独立来源需人工核验；矛盾证据保留供复核，不能自动转为事实'}
