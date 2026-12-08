"""One-message-at-a-time chat workflow for Studio Skills. JSON in/out, no stdin prompts."""
import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

import tradepilot as tp
import wizard
from task_runtime import begin_task, current_task_id, finish_task
from skill_runtime import begin_skill, finish_skill
from config.settings import load_settings
from domain.common import url as validate_url
from services.integration_config import activate_secret, delete_secret, save_secret

INTEGRATION_QUESTIONS = {
    'select': '是否启用外部服务？回复 Apollo、Hunter、IMAP、SMTP 或「跳过」；已启用服务可回复「停用Hunter」等。Apollo/Hunter 可能产生供应商费用；默认均不调用。',
    'secret': '请提供该服务的 API Key 或邮箱应用密码。仅保存到本机权限为 0600 的凭据文件，不写入 TradePilot 数据库；Studio 聊天记录仍可能保存这条消息。如需避免聊天记录，请由部署管理员通过安全输入设置凭据。',
    'confirm': '配置已暂存。回复「确认启用」才激活，或「取消」删除暂存凭据。',
    'disable_confirm': '回复「确认停用」删除该服务凭据并撤销启用状态，或回复「取消」保留原配置。',
}
SERVICE_LABELS = {'Apollo': 'apollo', 'Hunter': 'hunter', 'IMAP': 'imap', 'SMTP': 'smtp'}
DETAIL_FIELDS = {
    'apollo': ('max_calls',), 'hunter': ('max_calls',),
    'imap': ('host', 'port', 'mailbox', 'user', 'authorized_by'),
    'smtp': ('host', 'port', 'from', 'user', 'authorized_by'),
}
DETAIL_QUESTIONS = {
    'max_calls': '你批准最多调用该付费接口多少次？请回复 1～100 的整数。实际费用由供应商账户定价决定。',
    'host': '邮箱服务器地址是什么？',
    'port': '邮箱服务器端口是什么？IMAP 常见为 993，SMTP SSL 常见为 465。',
    'mailbox': '已授权的收件邮箱地址是什么？',
    'from': '发件地址是什么？',
    'user': '邮箱登录用户名是什么？',
    'authorized_by': '谁授权访问该邮箱？请提供授权人姓名或身份标识。',
}
PROFILE_FIELDS = ('supplier', 'product', 'application', 'countries', 'industries', 'roles')
PROFILE_LISTS = frozenset({'countries', 'industries', 'roles', 'company_types', 'product_capabilities'})
PROFILE_ALLOWED = frozenset(PROFILE_FIELDS) | PROFILE_LISTS | {'supplier_website'}


def _profile_update(db, run, changes):
    if run['stage'] not in (*PROFILE_FIELDS, 'icp_approval'):
        raise ValueError('只有客户画像阶段可以修改画像')
    if not isinstance(changes, dict) or not changes or set(changes) - PROFILE_ALLOWED:
        raise ValueError('画像更新必须只包含已支持的字段')
    normalized = {}
    for key, value in changes.items():
        if key == 'supplier_website':
            if not isinstance(value, str) or not value.strip():
                raise ValueError('supplier_website 必须是官网地址')
            website = value.strip()
            normalized[key] = validate_url('https://' + website if website.startswith('www.') else website)
        elif key in PROFILE_LISTS:
            if not isinstance(value, list) or (key != 'product_capabilities' and not value) or any(
                    not isinstance(item, str) or not item.strip() for item in value):
                raise ValueError(f'{key} 必须是有效的字符串数组')
            normalized[key] = [item.strip() for item in value]
        else:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f'{key} 必须是非空文字')
            normalized[key] = value.strip()
    state = run['state']
    proposed = {**state, **normalized}
    missing = [key for key in PROFILE_FIELDS if key not in proposed]
    if missing:
        state.update(normalized)
        run['stage'] = missing[0]
        return '已记录你提供的画像信息；请补充下一项。'
    profile = {key: proposed[key] for key in PROFILE_FIELDS}
    profile.update({key: proposed[key] for key in ('company_types', 'product_capabilities',
                                                  'supplier_website')
                    if key in proposed})
    result = tp.icp_create(db, profile)
    state.update(normalized)
    state['icp_id'] = result['icp_id']
    run['stage'] = 'icp_approval'
    return f'已生成新的客户画像草案：{json.dumps(result, ensure_ascii=False)}。请核对后明确回复「确认」或「修改」。'


def _integration_details(service, value):
    if isinstance(value, str):
        parts = [part.strip().split('=', 1) for part in value.split(';') if part.strip()]
        if any(len(part) != 2 for part in parts):
            raise ValueError('请按 字段=值;字段=值 提供参数')
        value = {key.strip(): item.strip() for key, item in parts}
    if not isinstance(value, dict):
        raise ValueError('请提供配置参数')
    required = DETAIL_FIELDS[service]
    if set(value) != set(required) or any(not str(value[key]).strip() for key in required):
        raise ValueError('配置字段不完整或包含未知字段；请按当前提示提供')
    result = {key: str(value[key]).strip() for key in required}
    if service in ('apollo', 'hunter'):
        if not result['max_calls'].isdigit() or not 1 <= int(result['max_calls']) <= 100:
            raise ValueError('max_calls 必须为 1 至 100 的整数')
        result['max_calls'] = int(result['max_calls'])
    else:
        if not result['port'].isdigit() or not 1 <= int(result['port']) <= 65535:
            raise ValueError('端口无效')
        result['port'] = int(result['port'])
        if service == 'imap' and '@' not in result['mailbox']:
            raise ValueError('邮箱地址无效')
        if service == 'smtp' and '@' not in result['from']:
            raise ValueError('发件地址无效')
    return result


def _integration_reply(run, conversation, value):
    setup_state = run['state']['integration_setup']
    phase = setup_state['phase']
    if value == '取消' or (phase == 'select' and value == '跳过'):
        if setup_state.get('service'):
            delete_secret(conversation, setup_state['service'], pending=True)
        del run['state']['integration_setup']
        return '外部服务配置已结束；原客户开发流程继续。'
    if phase == 'select':
        if isinstance(value, str) and value.startswith('停用'):
            service = SERVICE_LABELS.get(value.removeprefix('停用').strip())
            if not service or service not in run['state'].get('integrations', {}):
                raise ValueError('该服务尚未启用')
            setup_state.update(service=service, phase='disable_confirm')
            return f'即将停用 {service}，等待你确认。'
        service = SERVICE_LABELS.get(value)
        if service is None:
            raise ValueError('请回复 Apollo、Hunter、IMAP、SMTP 或「跳过」')
        setup_state.update(service=service, phase='details')
        return f'已选择 {service}；尚未启用。'
    if phase == 'details':
        service = setup_state['service']
        fields = setup_state.setdefault('fields', {})
        if isinstance(value, dict) or isinstance(value, str) and '=' in value:
            config = _integration_details(service, value)
        else:
            current = next(field for field in DETAIL_FIELDS[service] if field not in fields)
            if not isinstance(value, str) or not value.strip():
                raise ValueError('请提供当前询问的配置参数')
            fields[current] = value.strip()
            if len(fields) < len(DETAIL_FIELDS[service]):
                return '已记录这一项配置。'
            config = _integration_details(service, fields)
        setup_state['config'] = config
        setup_state.pop('fields', None)
        setup_state['phase'] = 'secret'
        return '参数已暂存；下一步提供 API Key 或应用密码。'
    if phase == 'secret':
        save_secret(conversation, setup_state['service'], value, pending=True)
        setup_state['phase'] = 'confirm'
        return '凭据已暂存，等待确认。'
    if phase == 'disable_confirm':
        if value != '确认停用':
            raise ValueError('请回复「确认停用」或「取消」')
        service = setup_state['service']
        delete_secret(conversation, service)
        run['state'].get('integrations', {}).pop(service, None)
        del run['state']['integration_setup']
        return f'{service} 已停用，凭据已删除。'
    if value != '确认启用':
        raise ValueError('请回复「确认启用」或「取消」')
    service = setup_state['service']
    activate_secret(conversation, service)
    run['state'].setdefault('integrations', {})[service] = {
        **setup_state['config'], 'enabled': True, 'confirmed_at': tp.now()}
    del run['state']['integration_setup']
    return f'{service} 已启用；每次实际调用仍需由你明确要求。'

QUESTIONS = {
    'supplier': '你公司的名称是什么？',
    'product': '请介绍要开发海外客户的产品和已确认的核心能力。可直接用文字描述，也可以先在聊天中上传产品资料，让助手提取已确认信息后请你核对。',
    'application': '产品主要用于什么场景？',
    'countries': '希望开发哪些国家或地区？多个请用逗号分开。',
    'industries': '目标客户属于哪些行业？多个请用逗号分开。',
    'roles': '希望联系客户企业的哪些岗位？例如采购经理、工程负责人。多个请用逗号分开。',
    'icp_approval': '这是你的客户画像。请回复「确认」进入找客户，或回复「修改」重新填写；不会擅自扩大产品适用范围。',
    'candidate_choice': '要启用 Apollo/Hunter 等可能收费的联系人服务吗？可回复「配置外部服务」逐项确认；默认跳过。现在找客户可回复「搜索」获取公开参考，或提供已核实的企业名称、官网与来源 URL；没有资料可回复「暂停」。',
    'candidate_import': '请在聊天中提供已核实的企业名称、官网 URL、发现来源 URL（可附国家、行业、来源摘录）。也可以逐家提供；回复「完成」进入研究。搜索网页标题不能直接当企业事实。',
    'evidence_choice': '需要继续补充该企业的业务证据吗？请提供原始页面 URL、原文摘录、它直接证明了什么；或回复「评估」。公开活动不等于采购意向。',
    'evidence_review': '请助手打开原始页面核对摘录；核对一致后提交「确认核验」，无法核实时提交「跳过」。此项核验记录为 Agent 操作；不要把推测当作事实。',
    'qualification_review': '该客户达到资格待审门槛。回复「通过」或「拒绝」；通过仅表示值得开发，不证明其准备采购。',
    'next_company': '该企业已研究完毕。回复「继续」研究下一家，或「完成」生成报告。',
    'draft_choice': '要为已通过资格的客户准备开发邮件草稿吗？回复「草稿」或「跳过」。如需真实邮箱，可先回复「配置外部服务」选择 IMAP/SMTP；不会自动发信。',
    'draft_input': '请提供联系人岗位、信息来源 URL、邮件主题和正文；可附联系人姓名与邮箱。若暂时没有，回复「跳过」。草稿仅保存，不审批、不发送。',
}


def setup(db):
    db.execute('''CREATE TABLE IF NOT EXISTS chat_runs (
      id INTEGER PRIMARY KEY, conversation TEXT NOT NULL UNIQUE, stage TEXT NOT NULL,
      state TEXT NOT NULL, updated_at TEXT NOT NULL)''')
    db.commit()


def get(db, conversation):
    setup(db)
    row = db.execute('SELECT * FROM chat_runs WHERE conversation=?', (conversation,)).fetchone()
    if row is None:
        return None
    return {'id': row['id'], 'conversation': row['conversation'], 'stage': row['stage'], 'state': json.loads(row['state'])}


def store(db, run):
    with db:
        db.execute('UPDATE chat_runs SET stage=?,state=?,updated_at=? WHERE id=?',
                   (run['stage'], json.dumps(run['state'], ensure_ascii=False), tp.now(), run['id']))


def start(db, conversation):
    setup(db)
    existing = get(db, conversation)
    if existing and existing['stage'] != 'done':
        return existing
    if existing:
        with db:
            db.execute('UPDATE chat_runs SET conversation=? WHERE id=?',
                       (f'{conversation}#archived-{existing["id"]}', existing['id']))
    initial_state = {'integrations': existing['state'].get('integrations', {})} if existing else {}
    with db:
        identifier = db.execute('INSERT INTO chat_runs(conversation,stage,state,updated_at) VALUES(?,?,?,?)',
                                (conversation, 'supplier', json.dumps(initial_state, ensure_ascii=False),
                                 tp.now())).lastrowid
    return get(db, conversation)


def answer(db, run, extras=None):
    stage = run['stage']
    state = run['state']
    profile_keys = PROFILE_FIELDS
    confirmed = {key: state[key] for key in profile_keys if key in state}
    for key in ('company_types', 'product_capabilities', 'supplier_website'):
        if key in state:
            confirmed[key] = state[key]
    missing = [key for key in profile_keys if key not in confirmed]
    pending = ('icp' if stage == 'icp_approval' else
               'qualification' if stage == 'qualification_review' else None)
    summary = f"阶段:{stage}; 已填字段:{','.join(confirmed)}; 待填字段:{','.join(missing)}; 待审批:{pending or '无'}"
    result = {'run_id': run['id'], 'stage': stage, 'question': QUESTIONS.get(stage),
              'confirmed_parameters': confirmed, 'missing_fields': missing,
              'pending_approval': pending, 'summary': summary,
              'progress': {'supplier': '1/5 客户画像', 'product': '1/5 客户画像',
                           'application': '1/5 客户画像', 'countries': '1/5 客户画像',
                           'industries': '1/5 客户画像', 'roles': '1/5 客户画像',
                           'icp_approval': '1/5 客户画像', 'candidate_choice': '2/5 企业发现',
                           'candidate_import': '2/5 企业发现', 'evidence_choice': '3/5 客户研究',
                           'evidence_review': '3/5 客户研究', 'qualification_review': '3/5 客户研究',
                           'next_company': '3/5 客户研究', 'draft_choice': '4/5 触达草稿',
                           'draft_input': '4/5 触达草稿', 'done': '5/5 报告交付'}[stage],
              'done': stage == 'done'}
    result['integrations'] = state.get('integrations', {})
    if stage == 'candidate_choice' and state.get('integration_declined'):
        result['question'] = '要开始找客户吗？回复「搜索」获取公开搜索参考，或提供已核实的企业名称、官网与发现来源 URL；没有资料可回复「暂停」。'
    if stage == 'qualification_review':
        from services.scoring import calculate_scores
        company_id = state['current_company_id']
        company = tp.row(db, 'SELECT id,name,website,score FROM companies WHERE id=?', (company_id,))
        assessment = calculate_scores(db, company_id)
        latest = tp.row(db, '''SELECT rationale FROM qualification_records
            WHERE company_id=? ORDER BY id DESC LIMIT 1''', (company_id,))
        evidence = [dict(item) for item in db.execute('''
            SELECT claim,excerpt,source_url FROM evidence_records
            WHERE company_id=? AND verification='verified' AND source_type!='discovery'
            ORDER BY id''', (company_id,))]
        result['qualification_candidate'] = {
            **dict(company), 'rationale': latest['rationale'],
            'unverified_dimensions': [key for key, detail in assessment['dimensions'].items()
                                      if detail['status'] == 'unknown'],
            'evidence': evidence}
        result['question'] = (f'请审核企业 #{company["id"]} {company["name"]} 的客户资格；'
                              '查看已核验证据和原始 URL 后，明确回复「通过」或「拒绝」。')
    if state.get('integration_setup'):
        setup_state = state['integration_setup']
        phase = setup_state['phase']
        result['integration_status'] = {'select': 'awaiting_choice', 'details': 'awaiting_details',
                                        'secret': 'awaiting_secret', 'confirm': 'awaiting_confirmation',
                                        'disable_confirm': 'awaiting_disable_confirmation'}[phase]
        if phase == 'details':
            field = next(field for field in DETAIL_FIELDS[setup_state['service']]
                         if field not in setup_state.get('fields', {}))
            result['question'] = DETAIL_QUESTIONS[field]
        else:
            result['question'] = INTEGRATION_QUESTIONS[phase]
    if extras:
        result.update(extras)
    return result


def next_research(db, run):
    state = run['state']
    pending = [cid for cid in state['company_ids'] if cid not in state.get('reviewed_ids', [])]
    if pending:
        state['current_company_id'] = pending[0]
        run['stage'] = 'evidence_choice'
        company = tp.row(db, 'SELECT name,website FROM companies WHERE id=?', (pending[0],))
        return f'现在研究：{company["name"]}（{company["website"]}）。'
    run['stage'] = 'draft_choice'
    return '企业研究已完成。'


def complete(db, run, output):
    state = run['state']
    # Reuse report export without the interactive wizard.
    export_run = {'id': run['id'], 'stage': 'export', 'state': {'icp_id': state['icp_id'], 'company_ids': state.get('company_ids', [])}}
    export_skill_id = begin_skill(db, current_task_id(), '05-acquisition-intelligence',
                                  {'stage': 'export', 'run_id': run['id']})
    try:
        folder = wizard.export(db, export_run, output, persist=False)
    except Exception:
        finish_skill(db, export_skill_id, 'failed')
        raise
    finish_skill(db, export_skill_id, 'completed', {'output_dir': str(folder)})
    state['output_dir'] = str(folder)
    run['stage'] = 'done'
    return f'报告已生成：{folder}。没有自动发信。'


def _step(db, conversation, payload, output='outputs'):
    if not isinstance(conversation, str) or not conversation.strip():
        raise ValueError('需要非空的 Studio 会话标识；不同用户不要复用同一标识')
    if not isinstance(payload, dict):
        raise ValueError('输入必须为 JSON 对象')
    action = payload.get('action', 'status')
    if action == 'start':
        run = start(db, conversation)
        return answer(db, run, {'notice': '从第一步开始；每次只需回答一个问题，可以随时暂停或查看进度。'})
    run = get(db, conversation)
    if run is None:
        raise ValueError('尚未开始；请先发送「开始开发客户」')
    if action == 'status':
        return answer(db, run, {'notice': '请明确选择当前审批选项；「继续」不会代替审批。'}
                      if payload.get('clarify_approval') else None)
    if action == 'profile-update':
        notice = _profile_update(db, run, payload.get('value'))
        store(db, run)
        return answer(db, run, {'notice': notice})
    if action == 'integration-menu':
        pending = run['state'].get('integration_setup')
        if pending and pending.get('service'):
            delete_secret(conversation, pending['service'], pending=True)
        run['state']['integration_setup'] = {'phase': 'select'}
        store(db, run)
        return answer(db, run, {'notice': '你可以逐项决定是否启用；选择「跳过」继续原流程。'})
    if action == 'classify-intent':
        from services.jev_structured import review_structured
        message = payload.get('message')
        if not isinstance(message, str) or not message.strip():
            raise ValueError('待分类消息不能为空')
        extras = {'intent_advice': review_structured(db, 'chat-intent', {'message': message})}
        if payload.get('clarify_approval'):
            extras['notice'] = '请明确选择当前审核选项；模型意图建议不会替你审批。'
        return answer(db, run, extras)
    if action != 'reply':
        raise ValueError('action 必须是 start/status/reply/message/classify-intent')
    stage, state = run['stage'], run['state']
    value = payload.get('value')
    if state.get('integration_setup'):
        notice = _integration_reply(run, conversation, value)
        store(db, run)
        return answer(db, run, {'notice': notice})
    if isinstance(value, dict) and stage not in ('candidate_choice', 'candidate_import', 'evidence_choice', 'draft_input'):
        raise ValueError('本步骤请使用文字或确认选项回答')
    notice = None
    if stage in ('supplier', 'product', 'application', 'countries', 'industries', 'roles'):
        if not isinstance(value, str) or not value.strip():
            raise ValueError('请提供具体内容；如不确定可向助手描述现状，不必填写代码或 JSON')
        state[stage] = [x.strip() for x in re.split(r'[,，;；、]', value) if x.strip()] if stage in ('countries', 'industries', 'roles') else value.strip()
        remaining = [key for key in PROFILE_FIELDS if key not in state]
        run['stage'] = remaining[0] if remaining else 'icp_approval'
        if run['stage'] == 'icp_approval':
            profile = {key: state[key] for key in PROFILE_FIELDS}
            profile.update({key: state[key] for key in ('company_types', 'product_capabilities',
                                                       'supplier_website')
                            if key in state})
            result = tp.icp_create(db, profile)
            state['icp_id'] = result['icp_id']
            notice = f'客户画像草案：{json.dumps(result, ensure_ascii=False)}'
    elif stage == 'icp_approval':
        if value == '修改':
            run['stage'] = 'supplier'
            notice = '原草案保留；请重新填写，确认后创建新版本。'
        elif value == '确认':
            tp.approve_icp(db, state['icp_id'], 'Studio 聊天确认选项（来源未验真）')
            resume = state.pop('resume_after_icp_approval', None)
            current_id = state.get('current_company_id')
            if (isinstance(resume, dict) and resume.get('icp_id') == state['icp_id']
                    and resume.get('stage') == 'qualification_review'
                    and current_id in state.get('company_ids', [])
                    and tp.row(db, 'SELECT status FROM companies WHERE id=?', (current_id,))['status'] == 'pending_review'):
                run['stage'] = 'qualification_review'
                notice = '客户画像已确认。继续审核此前保留的企业资格，等待你明确选择。'
            else:
                if resume is not None:
                    for key in ('company_ids', 'reviewed_ids', 'current_company_id',
                                'evidence_id', 'output_dir'):
                        state.pop(key, None)
                run['stage'] = 'candidate_choice'
                notice = '客户画像已确认。可回复「配置外部服务」选择 Apollo/Hunter 或真实邮箱；也可直接继续找客户。'
        else:
            raise ValueError('请回复「确认」或「修改」')
    elif stage == 'candidate_choice':
        if value in ('不使用', '暂不使用', '跳过'):
            state['integration_declined'] = True
            notice = '已跳过付费联系人服务；仍可继续公开搜索或提供已核实企业。'
        elif value == '暂停':
            notice = '已保存进度。下次发送「继续开发客户」即可接着做。'
        elif value == '搜索':
            hits = tp.search_candidates(db, state['icp_id'], 10)
            run['stage'] = 'candidate_import'
            notice = '搜索命中仅供参考，不自动入库。' + json.dumps(hits, ensure_ascii=False)
        else:
            run['stage'] = 'candidate_import'
            if not isinstance(value, dict):
                notice = '请提供企业名称、核实过的官网和发现来源 URL。'
    if run['stage'] == 'candidate_import' and stage in ('candidate_import', 'candidate_choice') and value != '搜索' and value != '暂停':
        if value == '完成':
            if not state.get('company_ids'):
                raise ValueError('尚无已核实企业；请先提供一家企业的名称、官网和发现来源')
            notice = next_research(db, run)
        elif isinstance(value, dict):
            item = {k: value.get(k) for k in ('name', 'website', 'source_url', 'country', 'industry', 'source_excerpt')}
            found = tp.discover(db, state['icp_id'], [item])
            ids = state.setdefault('company_ids', [])
            if found[0]['company_id'] not in ids:
                ids.append(found[0]['company_id'])
            notice = f'已保存企业 #{found[0]["company_id"]}，目前 {len(ids)} 家；可以再提供一家，或回复「完成」。'
        elif notice is None:
            raise ValueError('请提供企业信息，或回复「完成」')
    elif stage == 'evidence_choice':
        cid = state['current_company_id']
        if value == '评估':
            result = tp.assess(db, cid)
            if result['decision'] == 'pending_review':
                run['stage'] = 'qualification_review'
            else:
                state.setdefault('reviewed_ids', []).append(cid)
                run['stage'] = 'next_company'
            notice = json.dumps(result, ensure_ascii=False)
        elif isinstance(value, dict):
            tp.add_evidence(db, cid, value)
            db.commit()
            item = db.execute('SELECT id,claim,source_url FROM evidence_records WHERE company_id=? ORDER BY id DESC LIMIT 1', (cid,)).fetchone()
            state['evidence_id'] = item['id']
            run['stage'] = 'evidence_review'
            notice = f'待核验证据 #{item["id"]}：{item["claim"]}，来源：{item["source_url"]}'
        else:
            raise ValueError('请提供证据的 claim/excerpt/source_url/source_type，或回复「评估」')
    elif stage == 'evidence_review':
        if value == '确认核验':
            tp.verify_evidence(db, state['evidence_id'], 'Studio Agent 网页核对（非用户审批）')
            notice = '已记录助手网页核验；公开信号不等于采购意向。'
        elif value == '跳过':
            notice = '证据保持未核验，不计入资格评分。'
        else:
            raise ValueError('请回复「确认核验」或「跳过」')
        run['stage'] = 'evidence_choice'
    elif stage == 'qualification_review':
        if value not in ('通过', '拒绝'):
            raise ValueError('请回复「通过」或「拒绝」')
        cid = state['current_company_id']
        tp.qualify(db, cid, 'Studio 聊天资格选项（来源未验真）', 'qualified' if value == '通过' else 'rejected')
        state.setdefault('reviewed_ids', []).append(cid)
        run['stage'] = 'next_company'
        notice = f'企业 #{cid} 资格：{value}。'
    elif stage == 'next_company':
        if value not in ('继续', '完成'):
            raise ValueError('请回复「继续」或「完成」')
        if value == '完成':
            remaining = [cid for cid in state['company_ids'] if cid not in state.get('reviewed_ids', [])]
            if remaining:
                notice = f'还有 {len(remaining)} 家未研究，将在报告中标记未完成；'
                run['stage'] = 'draft_choice'
            else:
                run['stage'] = 'draft_choice'
                notice = '所有企业已研究；'
        if run['stage'] != 'draft_choice':
            notice = next_research(db, run)
    elif stage == 'draft_choice':
        if value == '草稿':
            qualified = db.execute("SELECT id,name FROM companies WHERE icp_id=? AND status='qualified'", (state['icp_id'],)).fetchall()
            if not qualified:
                notice = '暂无已通过资格企业，不能生成触达草稿。'
            else:
                run['stage'] = 'draft_input'
                notice = '可选企业：' + ', '.join(f'#{x["id"]} {x["name"]}' for x in qualified)
        elif value == '跳过':
            notice = complete(db, run, output)
        else:
            raise ValueError('请回复「草稿」或「跳过」')
    elif stage == 'draft_input':
        if value == '跳过':
            notice = complete(db, run, output)
        elif isinstance(value, dict):
            cid = value.get('company_id')
            if not isinstance(cid, int) or cid not in state.get('company_ids', []):
                raise ValueError('请指定本轮已研究的 company_id')
            person = tp.contact(db, cid, value)
            draft = tp.draft(db, cid, person['contact_id'], value.get('subject'), value.get('body'))
            notice = f'草稿 #{draft["draft_id"]} 已保存，未审批也未发送。' + complete(db, run, output)
        else:
            raise ValueError('请提供 company_id、job_title、source_url、subject、body 等信息，或回复「跳过」')
    elif stage == 'done':
        notice = '此轮已完成。发送「开始开发客户」可以新建一轮。'
    store(db, run)
    return answer(db, run, {'notice': notice, 'output_dir': state.get('output_dir')})


def step(db, conversation, payload, output='outputs'):
    from services.chat_router import route_chat_input
    previous = get(db, conversation) if isinstance(conversation, str) and conversation.strip() else None
    route_stage = ('integration_setup' if previous and previous['state'].get('integration_setup')
                   else previous['stage'] if previous else None)
    normalized, chat_route = route_chat_input(payload, route_stage)
    task_id = begin_task(db, 'chat.step')
    from services.model_router import record_route, finish_route
    route_id, _ = record_route(db, 'chat.step')
    skill_run_id = None
    if chat_route['skill_name']:
        skill_run_id = begin_skill(db, task_id, chat_route['skill_name'],
            {'stage': chat_route['stage'], 'intent': chat_route['intent'],
             'run_id': previous['id'] if previous else None})
    try:
        result = _step(db, conversation, normalized, output)
    except Exception as exc:
        db.rollback()
        finish_route(db, route_id, 'failed')
        if skill_run_id is not None:
            finish_skill(db, skill_run_id, 'failed')
        finish_task(db, task_id, 'failed', exc)
        raise
    if skill_run_id is not None:
        finish_skill(db, skill_run_id, 'completed', result)
    finish_route(db, route_id, 'completed')
    finish_task(db, task_id, 'completed')
    result['task_id'] = task_id
    result['chat_route'] = chat_route
    return result


def main():
    try:
        default_db = load_settings().db_path
    except ValueError as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        return 1
    parser = argparse.ArgumentParser(description='Studio 聊天适配器；输入输出 JSON，用户无需运行此脚本')
    parser.add_argument('--db', default=default_db)
    parser.add_argument('--conversation', required=True)
    parser.add_argument('--output', default='outputs')
    parser.add_argument('--json', help='JSON 对象字符串，勿放个人资料于命令历史；推荐 --input')
    parser.add_argument('--input', help='JSON 输入文件路径')
    args = parser.parse_args()
    try:
        if bool(args.json) == bool(args.input):
            raise ValueError('必须且只能使用 --json 或 --input')
        payload = json.loads(Path(args.input).read_text(encoding='utf-8')) if args.input else json.loads(args.json)
        with tp.connect(args.db) as db:
            print(json.dumps(step(db, args.conversation, payload, args.output), ensure_ascii=False, indent=2))
    except (ValueError, OSError, sqlite3.Error, KeyError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
