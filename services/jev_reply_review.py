"""Classify imported reply text with JEV without changing sales state."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from uuid import uuid4

from providers.jev_provider import JevError, JevProvider
from services.model_gateway import ModelCallError, ModelGateway
from services.jev_cache import cache_model_version
from services.model_router import record_route, routed_evaluate
from services.model_router import POLICY_VERSION
from task_runtime import current_task_id, now


TEMPLATE_PATH = Path(__file__).resolve().parents[1] / 'intelligence' / 'jev_questions' / 'reply_review.v1.json'
MAX_BODY_CHARS = 3000


def _redact(text):
    return re.sub(r'\b[^\s@]+@[^\s@]+\.[^\s@]+\b', '[redacted-email]', text)


def review_reply(db, reply_id, *, provider=None, model=None, ttl_hours=24):
    if type(ttl_hours) is not int or not 1 <= ttl_hours <= 720:
        raise ValueError('缓存有效期必须在 1 至 720 小时之间')
    reply = db.execute('SELECT id,company_id,subject,body FROM inbound_replies WHERE id=?',
                       (reply_id,)).fetchone()
    if reply is None:
        raise ValueError('回复不存在')
    if len(reply['body']) > MAX_BODY_CHARS:
        raise ValueError('邮件正文超过 JEV 预算，请人工复核')
    template = json.loads(TEMPLATE_PATH.read_text(encoding='utf-8'))
    state = {'subject': _redact(reply['subject']), 'body': _redact(reply['body'])}
    if set(state) != set(template['input_fields']):
        raise ValueError('JEV 回复模板字段白名单不一致')
    serialized = json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    state_hash = sha256(serialized.encode('utf-8')).hexdigest()
    requested_model = model or os.environ.get('TRADEPILOT_JEV_MODEL')
    provider_name = provider.name if provider is not None else JevProvider.name
    resolved_model = cache_model_version(provider, requested_model)
    if resolved_model:
        previous = db.execute('''SELECT id,answers_json FROM jev_evaluations
            WHERE provider=? AND reply_id=? AND template_id=? AND template_version=?
              AND requested_model=? AND model_version=? AND state_hash=?
              AND rule_version=? AND status='completed' AND expires_at>?
            ORDER BY created_at DESC,rowid DESC LIMIT 1''',
            (provider_name, reply_id, template['template_id'], template['template_version'],
             requested_model or resolved_model, resolved_model, state_hash,
             POLICY_VERSION, now())).fetchone()
        if previous:
            record_route(db, template['operation'], company_id=reply['company_id'], status='cache_hit')
            return {'status': 'pending_human_review', 'reply_id': reply_id,
                    'company_id': reply['company_id'],
                    'evaluation_id': previous['id'], 'cached': True,
                    'answers': json.loads(previous['answers_json'])}
    try:
        result = routed_evaluate(db, provider,
                                  state, template['questions'], operation=template['operation'],
                                  skill_name=template['skill_name'], company_id=reply['company_id'],
                                  model=requested_model, provider_factory=JevProvider.from_environment)
    except (JevError, ModelCallError):
        return {'status': 'manual_review_required', 'reply_id': reply_id,
                'company_id': reply['company_id'],
                'cached': False, 'answers': None}
    actual_model = result.get('model_version') or result['model']
    identifier = str(uuid4())
    expires = (datetime.now(timezone.utc) + timedelta(hours=ttl_hours)).isoformat()
    with db:
        db.execute('''INSERT INTO jev_evaluations(id,task_id,company_id,reply_id,provider,operation,
            template_id,template_version,requested_model,model_version,state_hash,
            rule_version,answers_json,usage_json,status,expires_at,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (identifier, current_task_id(), reply['company_id'], reply_id, provider_name,
             template['operation'], template['template_id'], template['template_version'],
             requested_model or actual_model, actual_model, state_hash, POLICY_VERSION,
             json.dumps(result['answers'], ensure_ascii=False),
             json.dumps(result.get('usage', {})), 'completed', expires, now()))
    return {'status': 'pending_human_review', 'reply_id': reply_id,
            'company_id': reply['company_id'],
            'evaluation_id': identifier, 'cached': False, 'answers': result['answers']}
