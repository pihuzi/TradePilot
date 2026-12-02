"""Run batched JEV prospect screening as auditable advice only."""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from uuid import uuid4

from providers.jev_provider import JevProvider, JevError
from services.context_manager import company_context, persist_company_context
from services.jev_cache import cache_model_version
from services.model_router import record_route, routed_evaluate
from services.model_gateway import ModelGateway, ModelCallError
from services.scoring import load_rules
from task_runtime import current_task_id, now


TEMPLATE_PATH = Path(__file__).resolve().parents[1] / 'intelligence' / 'jev_questions' / 'prospect_screen.v1.json'


def review_company(db, company_id, *, provider=None, model=None, ttl_hours=24):
    if type(ttl_hours) is not int or not 1 <= ttl_hours <= 720:
        raise ValueError('缓存有效期必须在 1 至 720 小时之间')
    template = json.loads(TEMPLATE_PATH.read_text(encoding='utf-8'))
    rule_version = load_rules()['version']
    context = company_context(db, company_id, template['operation'], persist=False,
                              template_version=template['template_version'],
                              rule_version=rule_version)
    if set(context['state']) != set(template['input_fields']):
        raise ValueError('JEV 模板字段白名单与上下文不一致')
    requested_model = model or os.environ.get('TRADEPILOT_JEV_MODEL')
    provider_name = provider.name if provider is not None else JevProvider.name
    resolved_model = cache_model_version(provider, requested_model)
    if resolved_model:
        previous = db.execute('''SELECT id,answers_json,model_version FROM jev_evaluations
            WHERE provider=? AND company_id=? AND operation=? AND template_id=? AND template_version=?
              AND requested_model=? AND model_version=? AND state_hash=? AND rule_version=?
              AND status='completed' AND expires_at>?
            ORDER BY created_at DESC,rowid DESC LIMIT 1''',
            (provider_name, company_id, template['operation'], template['template_id'],
             template['template_version'], requested_model or resolved_model, resolved_model,
             context['context_hash'], rule_version, now())).fetchone()
        if previous:
            record_route(db, template['operation'], company_id=company_id, status='cache_hit')
            return {'status': 'pending_human_review', 'company_id': company_id,
                    'evaluation_id': previous['id'], 'cached': True,
                    'answers': json.loads(previous['answers_json']),
                    'evidence_refs': context['evidence_refs']}
    try:
        result = routed_evaluate(db, provider,
            context['state'], template['questions'],
            operation=template['operation'], skill_name=template['skill_name'],
            company_id=company_id, model=requested_model,
            provider_factory=JevProvider.from_environment)
    except (ModelCallError, JevError):
        return {'status': 'manual_review_required', 'company_id': company_id,
                'cached': False, 'answers': None, 'evidence_refs': context['evidence_refs']}
    actual_model = result.get('model_version') or result['model']
    identifier = str(uuid4())
    expires = (datetime.now(timezone.utc) + timedelta(hours=ttl_hours)).isoformat()
    with db:
        db.execute('''INSERT INTO jev_evaluations(id,task_id,company_id,provider,operation,
            template_id,template_version,requested_model,model_version,state_hash,
            rule_version,answers_json,usage_json,status,expires_at,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (identifier, current_task_id(), company_id, provider_name, template['operation'],
             template['template_id'], template['template_version'],
             requested_model or actual_model, actual_model, context['context_hash'],
             rule_version, json.dumps(result['answers'], ensure_ascii=False),
             json.dumps(result.get('usage', {})), 'completed', expires, now()))
    persist_company_context(db, context)
    return {'status': 'pending_human_review', 'company_id': company_id,
            'evaluation_id': identifier, 'cached': False, 'answers': result['answers'],
            'evidence_refs': context['evidence_refs']}
