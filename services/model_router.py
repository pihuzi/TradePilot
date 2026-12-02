"""Versioned advisory routing; business transitions retain existing gates."""

from skill_runtime import CLI_SKILLS


POLICY_VERSION = 'token-routing-v1'
JEV_OPERATIONS = frozenset({'prospect_relevance', 'company_type', 'product_match',
                            'evidence_support', 'reply_classification',
                            'followup_action', 'jev-review-company', 'jev-review-batch',
                            'jev-review-reply', 'jev-review-icp', 'jev-review-feedback',
                            'market_icp_classification', 'feedback_classification',
                            'intent_routing'})
HIGH_RISK = frozenset({'send', 'qualify', 'draft-approve', 'icp-approve',
                        'send-resume', 'bounce-record', 'followup-complete'})


def route_operation(operation, *, answer=None, calibrated=False, threshold=None):
    if operation not in CLI_SKILLS and operation not in JEV_OPERATIONS:
        raise ValueError('未知业务操作')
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
