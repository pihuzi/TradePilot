"""Read-only acquisition funnel, source quality and cost report."""


def _ratio(numerator, denominator):
    return round(numerator / denominator, 4) if denominator and numerator <= denominator else None


def acquisition_report(db, icp_id=None):
    if icp_id is not None and db.execute('SELECT 1 FROM icp_profiles WHERE id=?', (icp_id,)).fetchone() is None:
        raise ValueError('ICP 不存在')
    clause = ' AND c.icp_id=?' if icp_id is not None else ''
    args = (icp_id,) if icp_id is not None else ()

    def count(where='', joins=''):
        return db.execute(f'''SELECT COUNT(DISTINCT c.id) FROM companies c {joins}
            WHERE 1=1 {clause} {where}''', args).fetchone()[0]

    candidates = db.execute('SELECT COUNT(*) FROM prospect_candidates WHERE ? IS NULL OR icp_id=?',
                            (icp_id, icp_id)).fetchone()[0]
    funnel = {
        'candidates': candidates,
        'discovered': count(),
        'researched': count(" AND e.source_type!='discovery'", 'JOIN evidence_records e ON e.company_id=c.id'),
        'qualified': count(" AND c.status='qualified'"),
        'contacted': count(" AND a.status='sent'", 'JOIN outreach_drafts d ON d.company_id=c.id JOIN email_activities a ON a.draft_id=d.id'),
        'replied': count(" AND (EXISTS(SELECT 1 FROM inbound_replies r WHERE r.company_id=c.id) OR EXISTS(SELECT 1 FROM conversion_events v WHERE v.company_id=c.id AND v.event IN ('reply_positive','reply_negative')))"),
        'opportunities': count(" AND v.event='opportunity'", 'JOIN conversion_events v ON v.company_id=c.id'),
    }
    rates = {
        'candidate_to_discovered': _ratio(funnel['discovered'], funnel['candidates']),
        'discovered_to_qualified': _ratio(funnel['qualified'], funnel['discovered']),
        'contacted_to_replied': _ratio(funnel['replied'], funnel['contacted']),
        'replied_to_opportunity': _ratio(funnel['opportunities'], funnel['replied']),
    }
    source_filter = 'WHERE p.icp_id=?' if icp_id is not None else ''
    sources = [dict(row) for row in db.execute(f'''SELECT s.provider,s.source_type,
        COUNT(DISTINCT s.candidate_id) AS candidates,
        COUNT(DISTINCT CASE WHEN p.promoted_company_id IS NOT NULL THEN s.candidate_id END) AS promoted,
        COUNT(DISTINCT CASE WHEN c.status='qualified' THEN s.candidate_id END) AS qualified
        FROM candidate_sources s JOIN prospect_candidates p ON p.id=s.candidate_id
        LEFT JOIN companies c ON c.id=p.promoted_company_id
        {source_filter} GROUP BY s.provider,s.source_type ORDER BY s.provider,s.source_type''', args)]
    for source in sources:
        source['qualified_rate'] = _ratio(source['qualified'], source['candidates'])
    legacy_cost = db.execute('SELECT COALESCE(SUM(amount),0) FROM cost_records').fetchone()[0]
    metered_cost = db.execute("SELECT COALESCE(SUM(amount),0) FROM call_usage WHERE currency='USD'").fetchone()[0]
    unknown_calls = db.execute('SELECT COALESCE(SUM(call_count),0) FROM call_usage WHERE amount IS NULL').fetchone()[0]
    other_currencies = {row['currency']: row['amount'] for row in db.execute('''
        SELECT currency,SUM(amount) AS amount FROM call_usage
        WHERE amount IS NOT NULL AND currency!='USD' GROUP BY currency''')}
    total_cost = round(legacy_cost + metered_cost, 6)
    global_qualified = funnel['qualified'] if icp_id is None else None
    cost = {'scope': 'global', 'known_usd': total_cost,
            'known_other_currencies': other_currencies, 'unknown_cost_calls': unknown_calls,
            'per_qualified': round(total_cost / global_qualified, 6) if global_qualified else None}
    icps = db.execute('''SELECT id,version,status FROM icp_profiles
        WHERE ? IS NULL OR id=? ORDER BY id''', (icp_id, icp_id)).fetchall()
    suggestions = []
    for icp in icps:
        sent = db.execute('''SELECT COUNT(DISTINCT c.id) FROM companies c
            JOIN outreach_drafts d ON d.company_id=c.id
            JOIN email_activities a ON a.draft_id=d.id AND a.status='sent'
            WHERE c.icp_id=?''', (icp['id'],)).fetchone()[0]
        positive = db.execute('''SELECT COUNT(DISTINCT c.id) FROM companies c
            JOIN conversion_events v ON v.company_id=c.id AND v.event='reply_positive'
            WHERE c.icp_id=?''', (icp['id'],)).fetchone()[0]
        suggestions.append({'icp_id': icp['id'], 'version': icp['version'],
            'status': 'pending_review', 'sent_companies': sent,
            'positive_reply_companies': positive,
            'positive_reply_rate': _ratio(positive, sent),
            'suggestion': ('样本不足；继续采集真实触达与回复，不自动调整 ICP'
                           if sent < 5 else '人工对照真实回复、来源质量与必要条件，审查下一版 ICP')})
    return {'icp_id': icp_id, 'funnel': funnel, 'conversion_rates': rates,
            'source_quality': sources, 'cost': cost, 'icp_suggestions': suggestions,
            'note': '候选不等于合格客户；来源统计仅涵盖有 candidate_sources 的候选'}
