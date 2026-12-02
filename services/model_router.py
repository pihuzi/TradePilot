"""Versioned advisory routing; business transitions retain existing gates."""

from skill_runtime import CLI_SKILLS
from task_runtime import current_task_id, now
from uuid import uuid4


POLICY_VERSION = 'token-routing-v1'
JEV_OPERATIONS = frozenset({'prospect_relevance', 'company_type', 'product_match',
                            'evidence_support', 'reply_classification',
                            'followup_action', 'jev-review-company', 'jev-review-batch',
                            'jev-review-reply', 'jev-review-icp', 'jev-review-feedback',
                            'market_icp_classification', 'feedback_classification',
                            'intent_routing'})
HIGH_RISK = frozenset({'send', 'qualify', 'draft-approve', 'icp-approve',
                        'send-resume', 'bounce-record', 'followup-complete'})
LLM_OPERATIONS = frozenset({'complex_analysis', 'email_composition', 'report_explanation'})
RULE_OPERATIONS = frozenset({'chat.step'})


def route_operation(operation, *, answer=None, calibrated=False, threshold=None):
    if operation not in CLI_SKILLS and operation not in JEV_OPERATIONS and operation not in LLM_OPERATIONS and operation not in RULE_OPERATIONS:
        raise ValueError('未知业务操作')
    if operation in LLM_OPERATIONS:
        return {'policy_version': POLICY_VERSION, 'engine': 'studio_agent',
                'action': 'delegate_to_host', 'reason': 'open_ended_generation'}
    if operation not in JEV_OPERATIONS:
        return {'policy_version': POLICY_VERSION, 'engine': 'rules',
                'action': 'existing_approval_gate' if operation in HIGH_RISK else 'execute_rules'}
    confidence = answer.get('confidence') if isinstance(answer, dict) else None
    if threshold is not None and (not isinstance(threshold, (int, float)) or
                                   isinstance(threshold, bool) or not 0 <= threshold <= 1):
        raise ValueError('置信度阈值无效')
    if calibrated and threshold is not None and isinstance(confidence, (int, float)) and confidence >= threshold:
        raise ValueError('缺少已验证的业务校准记录，不能启用自动推进')
    return {'policy_version': POLICY_VERSION, 'engine': 'jev',
            'action': 'human_review', 'confidence': confidence,
            'reason': 'uncalibrated' if not calibrated else 'below_threshold'}


def record_route(db, operation, *, company_id=None, status='selected'):
    decision = route_operation(operation)
    identifier = str(uuid4())
    with db:
        db.execute('''INSERT INTO model_route_decisions(
            id,task_id,company_id,operation,policy_version,engine,action,reason,status,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?)''',
            (identifier, current_task_id(), company_id, operation, decision['policy_version'],
             decision['engine'], decision['action'], decision.get('reason'), status, now()))
    return identifier, decision


def finish_route(db, identifier, status):
    if status not in ('completed', 'failed', 'cache_hit'):
        raise ValueError('无效路由状态')
    with db:
        db.execute('UPDATE model_route_decisions SET status=? WHERE id=?',
                   (status, identifier))


def routed_evaluate(db, provider, state, questions, *, operation, skill_name,
                    company_id=None, model=None, provider_factory=None):
    from services.model_gateway import ModelGateway
    from services.token_budget import check_budget
    import os
    identifier, decision = record_route(db, operation, company_id=company_id)
    if decision['engine'] != 'jev':
        raise ValueError('该操作不应由 JEV 执行')
    try:
        if provider is None:
            provider = provider_factory()
        limit = os.environ.get('TRADEPILOT_MAX_INPUT_TOKENS')
        try:
            max_tokens = int(limit) if limit else None
        except ValueError:
            raise ValueError('TRADEPILOT_MAX_INPUT_TOKENS 必须是正整数') from None
        budget = check_budget(state, questions, provider=provider, model=model,
                              max_tokens=max_tokens)
        result = ModelGateway(db, provider).evaluate(state, questions, operation=operation,
            skill_name=skill_name, company_id=company_id, model=model)
        result['token_budget'] = budget
    except Exception:
        finish_route(db, identifier, 'failed')
        raise
    finish_route(db, identifier, 'completed')
    return result
