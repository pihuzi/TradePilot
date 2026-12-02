"""Versioned low-risk JEV advice through Studio; never changes business state."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from uuid import uuid4

from providers.jev_provider import JevProvider, JevError
from services.model_gateway import ModelGateway, ModelCallError
from services.model_router import POLICY_VERSION
from services.jev_cache import cache_model_version
from services.model_router import record_route, routed_evaluate
from task_runtime import current_task_id, now

TEMPLATES = Path(__file__).resolve().parents[1] / 'intelligence' / 'jev_questions'
OPERATIONS = {
    'market-icp': 'market_icp.v1.json',
    'feedback': 'feedback_classification.v1.json',
    'chat-intent': 'chat_intent.v1.json',
}
EMAIL = re.compile(r'\b[^\s@]+@[^\s@]+\.[^\s@]+\b')
PHONE = re.compile(r'(?<!\w)(?:\+?\d[\d\s()\-]{7,}\d)(?!\w)')


def _clean(value):
    if isinstance(value, str):
        return PHONE.sub('[redacted-phone]', EMAIL.sub('[redacted-email]', value))
    if isinstance(value, list):
        return [_clean(item) for item in value]
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items()}
    return value


def review_structured(db, operation, source, *, company_id=None, provider=None, model=None,
                      ttl_hours=24):
    if operation not in OPERATIONS:
        raise ValueError('不支持的 JEV 判断场景')
    if type(ttl_hours) is not int or not 1 <= ttl_hours <= 720:
        raise ValueError('缓存有效期必须在 1 至 720 小时之间')
    if not isinstance(source, dict):
        raise ValueError('判断输入必须是对象')
    template = json.loads((TEMPLATES / OPERATIONS[operation]).read_text(encoding='utf-8'))
    fields = set(template['input_fields'])
    if not fields <= set(source):
        raise ValueError('缺少 JEV 必要字段')
    state = _clean({key: source[key] for key in template['input_fields']})
    serialized = json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    if len(serialized) > 5000:
        raise ValueError('JEV 上下文超过预算，请缩小输入')
    digest = sha256(serialized.encode('utf-8')).hexdigest()
    requested_model = model or os.environ.get('TRADEPILOT_JEV_MODEL')
    provider_name = provider.name if provider is not None else JevProvider.name
    resolved_model = cache_model_version(provider, requested_model)
    if resolved_model:
        previous = db.execute('''SELECT id,answers_json FROM jev_evaluations
            WHERE provider=? AND company_id IS ? AND operation=? AND template_id=?
              AND template_version=? AND requested_model=? AND model_version=?
              AND state_hash=? AND rule_version=? AND status='completed' AND expires_at>?
            ORDER BY created_at DESC,rowid DESC LIMIT 1''',
            (provider_name, company_id, template['operation'], template['template_id'],
             template['template_version'], requested_model or resolved_model,
             resolved_model, digest,
             POLICY_VERSION, now())).fetchone()
        if previous:
            record_route(db, template['operation'], company_id=company_id, status='cache_hit')
            return {'status': 'pending_human_review', 'evaluation_id': previous['id'],
                    'company_id': company_id, 'cached': True,
                    'answers': json.loads(previous['answers_json']), 'route': 'human_review'}
    try:
        result = routed_evaluate(db, provider,
            state, template['questions'], operation=template['operation'],
            skill_name=template['skill_name'], company_id=company_id, model=requested_model,
            provider_factory=JevProvider.from_environment)
    except (JevError, ModelCallError):
        return {'status': 'manual_review_required', 'company_id': company_id,
                'cached': False, 'answers': None, 'route': 'human_review'}
    actual_model = result.get('model_version') or result['model']
    identifier = str(uuid4())
    expires = (datetime.now(timezone.utc) + timedelta(hours=ttl_hours)).isoformat()
    with db:
        db.execute('''INSERT INTO jev_evaluations(id,task_id,company_id,provider,operation,
            template_id,template_version,requested_model,model_version,state_hash,
            rule_version,answers_json,usage_json,status,expires_at,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (identifier, current_task_id(), company_id, provider_name,
             template['operation'], template['template_id'], template['template_version'],
             requested_model or actual_model, actual_model, digest, POLICY_VERSION,
             json.dumps(result['answers'], ensure_ascii=False),
             json.dumps(result.get('usage', {})), 'completed', expires, now()))
    return {'status': 'pending_human_review', 'evaluation_id': identifier,
            'company_id': company_id, 'cached': False, 'answers': result['answers'],
            'route': 'human_review'}
