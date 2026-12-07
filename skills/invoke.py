"""Uniform business Skill invocation entry point for the main Agent."""

import sqlite3

from services import core
from skill_runtime import CLI_SKILLS, begin_skill, finish_skill
from skills.io_contract import SCHEMA_VERSION, validate_envelope
from task_runtime import begin_task, finish_task, now


class SkillInvocationError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


_SECRET_FIELDS = frozenset({'api_key', 'apikey', 'password', 'secret',
                            'access_token', 'refresh_token', 'smtp_password',
                            'hunter_key', 'apollo_key'})


def _contains_secret_field(value):
    if isinstance(value, dict):
        return any(str(key).lower() in _SECRET_FIELDS or _contains_secret_field(item)
                   for key, item in value.items())
    if isinstance(value, list):
        return any(_contains_secret_field(item) for item in value)
    return False


def _execute(db, operation: str, data: dict):
    """Map the shared operation names to existing Core services."""
    if operation == 'jev-review-icp':
        from services.jev_structured import review_structured
        import json
        icp = core.row(db, 'SELECT data FROM icp_profiles WHERE id=?', (data['icp_id'],))
        profile = json.loads(icp['data'])
        return review_structured(db, 'market-icp', profile, model=data.get('model'))
    if operation == 'jev-review-feedback':
        from services.jev_structured import review_structured
        record = core.row(db, 'SELECT company_id,event,note FROM conversion_events WHERE id=?',
                          (data['event_id'],))
        if record is None:
            raise ValueError('反馈记录不存在')
        return review_structured(db, 'feedback',
            {'event': record['event'], 'note': record['note'] or ''},
            company_id=record['company_id'], model=data.get('model'))
    if operation == 'icp-create':
        return core.icp_create(db, data['profile'])
    if operation == 'icp-approve':
        return core.approve_icp(db, data['id'], data['reviewer'])
    if operation == 'discover':
        return core.discover(db, data['icp_id'], data['candidates'])
    if operation == 'discover-sources':
        from providers.discovery import create_provider, discover_from_providers
        sources = data['sources']
        if not isinstance(sources, list) or not sources:
            raise ValueError('sources must be a nonempty array')
        providers = [create_provider(source) for source in sources]
        return discover_from_providers(db, data['icp_id'], providers, data.get('limit', 20))
    if operation == 'jev-review-company':
        from services.jev_company_review import review_company
        return review_company(db, data['company_id'], model=data.get('model'))
    if operation == 'jev-review-batch':
        from services.jev_company_batch import review_company_batch
        return review_company_batch(db, data['company_ids'], model=data.get('model'),
                                    batch_size=data.get('batch_size', 10))
    if operation == 'candidate-add':
        return core.candidate_add(db, data['icp_id'], data['candidate'])
    if operation == 'candidate-list':
        core.row(db, 'SELECT id FROM icp_profiles WHERE id=?', (data['icp_id'],))
        return [dict(row) for row in db.execute(
            'SELECT * FROM prospect_candidates WHERE icp_id=? ORDER BY id', (data['icp_id'],))]
    if operation == 'candidate-promote':
        return core.candidate_promote(db, data['candidate_id'], data['verified_data'], data['reviewer'])
    if operation == 'search':
        return core.search_candidates(db, data['icp_id'], data.get('limit', 10))
    if operation == 'fetch':
        return core.fetch_company(db, data['company_id'])
    if operation == 'research-site':
        from providers.research import research_website
        return research_website(db, data['company_id'], max_pages=data.get('max_pages', 6))
    if operation == 'cross-validate':
        from services.cross_validation import cross_validate_claim
        return cross_validate_claim(db, data['company_id'], data['claim'])
    if operation == 'research-report':
        from services.research_report import research_report
        return research_report(db, data['company_id'], data.get('rules_path'))
    if operation == 'evidence-add':
        core.row(db, 'SELECT id FROM companies WHERE id=?', (data['company_id'],))
        return core.add_evidence(db, data['company_id'], data['evidence'])
    if operation == 'evidence-list':
        return core.list_evidence(db, data['company_id'], data.get('category'))
    if operation == 'evidence-verify':
        return core.verify_evidence(db, data['id'], data['reviewer'])
    if operation == 'evidence-review-negative':
        return core.review_negative_evidence(db, data['id'], data['reviewer'])
    if operation == 'assess':
        return core.assess(db, data['company_id'], data.get('rules_path'))
    if operation == 'qualify':
        return core.qualify(db, data['company_id'], data['reviewer'], data['decision'],
                            data.get('rules_path'))
    if operation == 'report':
        return core.report(db, data['company_id'])
    if operation == 'contact-add':
        return core.contact(db, data['company_id'], data['contact'])
    if operation == 'contact-enrich':
        from providers.contacts import enrich_contacts
        return enrich_contacts(db, data['company_id'], data['source'], data.get('limit', 10))
    if operation == 'sales-state':
        from services.sales_state import sales_state
        return sales_state(db, data['draft_id'])
    if operation == 'contact-verify':
        return core.verify_contact(db, data['id'], data['reviewer'])
    if operation == 'contact-delivery-record':
        from services.contact_email import record_delivery_check
        return record_delivery_check(db, data['id'], data['status'],
                                     data['source'], data['reviewer'])
    if operation == 'draft':
        draft = data['draft']
        return core.draft(db, data['company_id'], data['contact_id'], draft.get('subject'), draft.get('body'))
    if operation == 'draft-generate':
        from services.outreach_template import generate_outreach_draft
        return generate_outreach_draft(db, data['company_id'], data['contact_id'],
                                       data['evidence_ids'])
    if operation == 'draft-approve':
        return core.approve_draft(db, data['id'], data['reviewer'])
    if operation == 'send':
        return core.send(db, data['id'], data.get('daily_limit', 20),
                         data.get('idempotency_key'), data.get('conversation'))
    if operation in ('send-stop', 'send-resume'):
        from services.send_control import set_send_stop
        return set_send_stop(db, operation == 'send-stop', data['reviewer'])
    if operation == 'bounce-record':
        from services.bounces import record_bounce
        return record_bounce(db, data['draft_id'], data['event_id'],
                             data['kind'], data['provider'], data['occurred_at'])
    if operation == 'send-result':
        from services.send_result import send_result
        return send_result(db, data['send_task_id'])
    if operation == 'reply-import':
        from services.replies import import_reply
        return import_reply(db, data)
    if operation == 'jev-review-reply':
        from services.jev_reply_review import review_reply
        return review_reply(db, data['reply_id'], model=data.get('model'))
    if operation == 'reply-evidence':
        from services.replies import reply_evidence
        return reply_evidence(db, data['reply_id'])
    if operation == 'followup-list':
        from services.replies import followup_list
        return followup_list(db, data['company_id'])
    if operation == 'followup-schedule':
        from services.followup_reminders import schedule_followup
        return schedule_followup(db, data['task_id'], data['due_at'], data['reason'])
    if operation == 'followup-due':
        from services.followup_reminders import due_followups
        return due_followups(db, data.get('as_of'), data.get('company_id'))
    if operation == 'followup-confirm':
        from services.followup_approval import confirm_followup
        return confirm_followup(db, data['task_id'], data['reviewer'],
                                data['decision'], data['note'])
    if operation == 'followup-complete':
        from services.followup_approval import complete_followup
        return complete_followup(db, data['task_id'], data['reviewer'])
    if operation == 'opportunity-create':
        from services.opportunities import create_opportunity
        return create_opportunity(db, data['company_id'], data['reply_id'],
                                  data['owner'], data['title'])
    if operation == 'opportunity-update':
        from services.opportunities import update_opportunity
        return update_opportunity(db, data['opportunity_id'], data['stage'],
                                  data['reviewer'], data.get('note', ''))
    if operation == 'opportunity-list':
        from services.opportunities import list_opportunities
        return list_opportunities(db, data['company_id'])
    if operation == 'mailbox-sync':
        from providers.mailbox import sync_mailbox
        return sync_mailbox(db, data['company_id'], data['source'], data.get('limit', 50))
    if operation == 'feedback':
        return core.feedback(db, data['company_id'], data['event'], data.get('note', ''))
    if operation == 'enrich-authorize':
        return core.enrichment(db, data['company_id'], data['provider'], data['provider_operation'],
                               data['cost'], data['budget'], data['reviewer'])
    if operation == 'stats':
        return core.stats(db)
    if operation == 'report-acquisition':
        from services.intelligence import acquisition_report
        return acquisition_report(db, data.get('icp_id'))
    if operation == 'report-acquisition-period':
        from services.periodic_acquisition import periodic_acquisition_report
        return periodic_acquisition_report(db, data['start'], data['end'], data.get('icp_id'))
    if operation == 'task-cost':
        from call_costs import task_cost
        return task_cost(db, data['target_task_id'])
    raise SkillInvocationError('UNKNOWN_OPERATION', f'Unsupported Skill operation: {operation}')


def _references(result):
    if not isinstance(result, dict):
        return []
    return [{'type': key.removesuffix('_id'), 'id': str(result[key])}
            for key in ('icp_id', 'candidate_id', 'company_id', 'evidence_id', 'contact_id', 'draft_id')
            if result.get(key) is not None]


def invoke_skill(db, request: dict) -> dict:
    """Validate, execute, audit and return a standard JSON output envelope."""
    errors = validate_envelope(request, 'input')
    if errors:
        raise SkillInvocationError('INVALID_INPUT', '; '.join(errors))
    if _contains_secret_field(request):
        raise SkillInvocationError('SECRET_IN_SKILL_INPUT',
                                   '请通过聊天配置流程提交密钥；Skill 输入不接受密钥字段')
    data = request['data']
    operation = data.get('operation')
    if not isinstance(operation, str) or operation not in CLI_SKILLS:
        raise SkillInvocationError('UNKNOWN_OPERATION', 'Unknown or missing operation')
    if CLI_SKILLS[operation] != request['skill_name']:
        raise SkillInvocationError('SKILL_MISMATCH', 'Operation belongs to another Skill')
    if db.execute('SELECT 1 FROM task_runs WHERE task_id=?', (request['task_id'],)).fetchone():
        raise SkillInvocationError('DUPLICATE_TASK_ID', 'task_id already exists')
    task_id = begin_task(db, f'skill.{operation}', task_id=request['task_id'])
    skill_run_id = begin_skill(db, task_id, request['skill_name'], request)
    output = {'schema_version': SCHEMA_VERSION, 'task_id': task_id,
              'skill_name': request['skill_name'], 'status': 'completed',
              'created_at': now().replace('+00:00', 'Z'), 'data': {},
              'references': [], 'error': None}
    route_id = None
    try:
        from services.model_router import record_route, finish_route, JEV_OPERATIONS
        if operation not in JEV_OPERATIONS:
            route_id, _ = record_route(db, operation, company_id=data.get('company_id'))
        result = _execute(db, operation, data)
        if route_id is not None:
            finish_route(db, route_id, 'completed')
        output['data'] = result if isinstance(result, dict) else {'items': result}
        output['references'] = _references(result)
        finish_skill(db, skill_run_id, 'completed', output)
        finish_task(db, task_id, 'completed')
    except (ValueError, KeyError, OSError, sqlite3.Error) as exc:
        if route_id is not None:
            finish_route(db, route_id, 'failed')
        output['status'] = 'failed'
        output['error'] = {'code': getattr(exc, 'code', 'BUSINESS_RULE_ERROR'),
                           'message': str(exc)}
        finish_skill(db, skill_run_id, 'failed', output)
        finish_task(db, task_id, 'failed', exc)
    return output
