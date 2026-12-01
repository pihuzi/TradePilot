"""Read-only acquisition funnel, source quality and cost report."""

from services.source_quality import source_quality, provider_effectiveness
from services.icp_effectiveness import icp_version_effectiveness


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
        'researched': count(" AND e.source_type!='discovery' AND e.verification='verified'",
                            'JOIN evidence_records e ON e.company_id=c.id'),
        'qualified': count(" AND c.status='qualified'"),
        'contacted': count(" AND a.status='sent'", 'JOIN outreach_drafts d ON d.company_id=c.id JOIN email_activities a ON a.draft_id=d.id'),
        'replied': count(" AND (EXISTS(SELECT 1 FROM inbound_replies r WHERE r.company_id=c.id) OR EXISTS(SELECT 1 FROM conversion_events v WHERE v.company_id=c.id AND v.event IN ('reply_positive','reply_negative')))"),
        'opportunities': count(" AND v.event='opportunity'", 'JOIN conversion_events v ON v.company_id=c.id'),
    }
    rates = {
        'candidate_to_discovered': _ratio(funnel['discovered'], funnel['candidates']),
        'discovered_to_researched': _ratio(funnel['researched'], funnel['discovered']),
        'researched_to_qualified': _ratio(funnel['qualified'], funnel['researched']),
        'discovered_to_qualified': _ratio(funnel['qualified'], funnel['discovered']),
        'qualified_to_contacted': _ratio(funnel['contacted'], funnel['qualified']),
        'contacted_to_replied': _ratio(funnel['replied'], funnel['contacted']),
        'replied_to_opportunity': _ratio(funnel['opportunities'], funnel['replied']),
    }
    sources = source_quality(db, icp_id)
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
    versions = icp_version_effectiveness(db, icp_id)
    suggestions = []
    for item in versions:
        if icp_id is not None and item['icp_id'] != icp_id:
            continue
        leader = next((version for version in versions
            if version['supplier_id'] == item['supplier_id']
            and version['assessment'] == 'observed_leader'), None)
        if item['assessment'] == 'sample_insufficient':
            action = 'collect_more_feedback'
            advice = '样本不足；继续收集真实触达和回复，再审查 ICP 条件'
        elif item['assessment'] == 'observed_leader':
            action = 'retain_version'
            advice = '当前版本正向回复率在可比较版本中领先；人工复核后保留现有画像'
        elif leader:
            action = 'review_against_leader'
            advice = f"对照第 {leader['version']} 版的国家、行业、角色及条件，人工审查调整"
        else:
            action = 'review_criteria'
            advice = '对照真实回复与资格结果，人工审查 ICP 条件'
        suggestions.append({'icp_id': item['icp_id'], 'version': item['version'],
            'status': 'pending_review', 'approval_required': True,
            'recommended_action': action,
            'comparison_icp_id': leader['icp_id'] if leader and action == 'review_against_leader' else None,
            'sent_companies': item['contacted'],
            'positive_reply_companies': item['positive_replies'],
            'positive_reply_rate': item['positive_reply_rate'],
            'basis': {'qualified': item['qualified'], 'contacted': item['contacted'],
                      'positive_replies': item['positive_replies'],
                      'positive_reply_rate': item['positive_reply_rate'],
                      'opportunities': item['opportunities']},
            'suggestion': advice})
    return {'icp_id': icp_id, 'funnel': funnel, 'conversion_rates': rates,
            'source_quality': sources,
            'provider_effectiveness': provider_effectiveness(db, icp_id),
            'icp_version_effectiveness': versions,
            'cost': cost, 'icp_suggestions': suggestions,
            'note': '候选不等于合格客户；来源统计仅涵盖有 candidate_sources 的候选'}
