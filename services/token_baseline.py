"""Read-only baseline for a fixed ICP cohort and recorded model calls."""

def baseline_report(db, icp_id):
    if db.execute('SELECT 1 FROM icp_profiles WHERE id=?', (icp_id,)).fetchone() is None:
        raise ValueError('ICP 不存在')
    candidates = db.execute('SELECT COUNT(*) FROM prospect_candidates WHERE icp_id=?',
                            (icp_id,)).fetchone()[0]
    companies = db.execute('SELECT COUNT(*) FROM companies WHERE icp_id=?',
                           (icp_id,)).fetchone()[0]
    qualified = db.execute("SELECT COUNT(*) FROM companies WHERE icp_id=? AND status='qualified'",
                           (icp_id,)).fetchone()[0]
    rows = db.execute('''SELECT input_tokens,output_tokens,cached_tokens,
        estimated_cost,latency_ms FROM llm_usage
        WHERE company_id IN (SELECT id FROM companies WHERE icp_id=?)''', (icp_id,)).fetchall()
    known = sum(row['estimated_cost'] or 0 for row in rows)
    return {'icp_id': icp_id, 'cohort_size': candidates,
            'tradepilot_model_usage': {'calls': len(rows),
                'input_tokens': sum(row['input_tokens'] or 0 for row in rows),
                'output_tokens': sum(row['output_tokens'] or 0 for row in rows),
                'cached_tokens': sum(row['cached_tokens'] or 0 for row in rows),
                'known_cost': round(known, 6),
                'unknown_cost_calls': sum(row['estimated_cost'] is None for row in rows),
                'latency_ms': sum(row['latency_ms'] for row in rows)},
            'studio_agent_usage': None,
            'total_model_cost': None,
            'quality': {'discovered': companies, 'qualified': qualified,
                        'qualified_precision': None, 'evidence_accuracy': None},
            'note': 'Studio 主控 LLM 用量与人工质量标签未导入，完整基线成本和质量未知'}
