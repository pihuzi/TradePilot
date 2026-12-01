"""Period report for companies first discovered in a date range."""

from datetime import date

from services.acquisition_cost import acquisition_cost


def _boundary(value):
    if not isinstance(value, str):
        raise ValueError('日期必须为 YYYY-MM-DD')
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise ValueError('日期必须为 YYYY-MM-DD') from error
    if parsed.isoformat() != value:
        raise ValueError('日期必须为 YYYY-MM-DD')
    return value + 'T00:00:00Z'


def _rate(numerator, denominator):
    return round(numerator / denominator, 4) if denominator and numerator <= denominator else None


def periodic_acquisition_report(db, start, end, icp_id=None):
    lower, upper = _boundary(start), _boundary(end)
    if lower >= upper:
        raise ValueError('end 必须晚于 start，结束日期不包含在统计内')
    if icp_id is not None and db.execute('SELECT 1 FROM icp_profiles WHERE id=?',
                                          (icp_id,)).fetchone() is None:
        raise ValueError('ICP 不存在')
    rows = db.execute('''SELECT c.id,c.status,
        EXISTS(SELECT 1 FROM evidence_records e WHERE e.company_id=c.id
            AND e.source_type<>'discovery' AND e.verification='verified') AS researched,
        EXISTS(SELECT 1 FROM outreach_drafts d JOIN email_activities a ON a.draft_id=d.id
            WHERE d.company_id=c.id AND a.status='sent') AS contacted,
        (EXISTS(SELECT 1 FROM inbound_replies r WHERE r.company_id=c.id)
         OR EXISTS(SELECT 1 FROM conversion_events v WHERE v.company_id=c.id
            AND v.event IN ('reply_positive','reply_negative'))) AS replied,
        EXISTS(SELECT 1 FROM conversion_events v WHERE v.company_id=c.id
            AND v.event='opportunity') AS opportunity
        FROM companies c WHERE c.created_at>=? AND c.created_at<?
          AND (? IS NULL OR c.icp_id=?)''', (lower, upper, icp_id, icp_id)).fetchall()
    funnel = {'discovered': len(rows),
              'researched': sum(bool(row['researched']) for row in rows),
              'qualified': sum(row['status'] == 'qualified' for row in rows),
              'contacted': sum(bool(row['contacted']) for row in rows),
              'replied': sum(bool(row['replied']) for row in rows),
              'opportunities': sum(bool(row['opportunity']) for row in rows)}
    stages = ('discovered', 'researched', 'qualified', 'contacted', 'replied', 'opportunities')
    rates = {f'{left}_to_{right}': _rate(funnel[right], funnel[left])
             for left, right in zip(stages, stages[1:])}
    rates['replied_to_opportunity'] = rates.pop('replied_to_opportunities')
    rates['discovered_to_qualified'] = _rate(funnel['qualified'], funnel['discovered'])
    cost = acquisition_cost(db, funnel['qualified'], start=lower, end=upper)
    cost['scope'] = 'period_global' if icp_id is None else 'period_global_cost_icp_cohort'
    if icp_id is not None:
        cost['per_qualified'] = None
        cost['per_qualified_known_usd'] = None
        cost['qualified_companies'] = None
    return {'period': {'start_inclusive': lower, 'end_exclusive': upper},
            'icp_id': icp_id, 'cohort_funnel': funnel, 'conversion_rates': rates,
            'cost': cost,
            'note': '漏斗为本期首次发现企业截至当前的状态；成本为本期记录费用。两者时间口径不同，单位成本只是已知 USD 的观察值'}
