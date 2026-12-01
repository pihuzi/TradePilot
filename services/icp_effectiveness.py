"""Observed conversion results for each immutable supplier ICP version."""


def _rate(numerator, denominator):
    return round(numerator / denominator, 4) if denominator else None


def icp_version_effectiveness(db, icp_id=None, *, min_contacted=5):
    if icp_id is not None and db.execute('SELECT 1 FROM icp_profiles WHERE id=?',
                                          (icp_id,)).fetchone() is None:
        raise ValueError('ICP 不存在')
    rows = db.execute('''SELECT p.id,p.supplier_id,p.version,p.status,
        (SELECT COUNT(*) FROM companies c WHERE c.icp_id=p.id) AS discovered,
        (SELECT COUNT(*) FROM companies c WHERE c.icp_id=p.id AND c.status='qualified') AS qualified,
        (SELECT COUNT(*) FROM companies c WHERE c.icp_id=p.id AND EXISTS(
            SELECT 1 FROM outreach_drafts d JOIN email_activities a ON a.draft_id=d.id
            WHERE d.company_id=c.id AND a.status='sent')) AS contacted,
        (SELECT COUNT(*) FROM companies c WHERE c.icp_id=p.id AND EXISTS(
            SELECT 1 FROM outreach_drafts d JOIN email_activities a ON a.draft_id=d.id
            WHERE d.company_id=c.id AND a.status='sent') AND EXISTS(
            SELECT 1 FROM conversion_events v WHERE v.company_id=c.id
              AND v.event='reply_positive')) AS positive_replies,
        (SELECT COUNT(*) FROM companies c WHERE c.icp_id=p.id AND EXISTS(
            SELECT 1 FROM outreach_drafts d JOIN email_activities a ON a.draft_id=d.id
            WHERE d.company_id=c.id AND a.status='sent') AND EXISTS(
            SELECT 1 FROM conversion_events v WHERE v.company_id=c.id
              AND v.event='opportunity')) AS opportunities
        FROM icp_profiles p
        WHERE ? IS NULL OR p.supplier_id=(SELECT supplier_id FROM icp_profiles WHERE id=?)
        ORDER BY p.supplier_id,p.version''', (icp_id, icp_id)).fetchall()
    result = []
    for row in rows:
        contacted = row['contacted']
        result.append({'icp_id': row['id'], 'supplier_id': row['supplier_id'],
            'version': row['version'], 'status': row['status'],
            'discovered': row['discovered'], 'qualified': row['qualified'],
            'contacted': contacted, 'positive_replies': row['positive_replies'],
            'opportunities': row['opportunities'],
            'qualified_rate': _rate(row['qualified'], row['discovered']),
            'positive_reply_rate': _rate(row['positive_replies'], contacted),
            'opportunity_rate': _rate(row['opportunities'], contacted),
            'assessment': 'sample_insufficient' if contacted < min_contacted else 'measured'})
    for supplier_id in {item['supplier_id'] for item in result}:
        eligible = [item for item in result if item['supplier_id'] == supplier_id
                    and item['assessment'] == 'measured']
        if not eligible:
            continue
        best_rate = max(item['positive_reply_rate'] for item in eligible)
        leaders = [item for item in eligible if item['positive_reply_rate'] == best_rate]
        if best_rate > 0 and len(leaders) == 1:
            leaders[0]['assessment'] = 'observed_leader'
    return result
