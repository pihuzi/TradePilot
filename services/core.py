"""TradePilot business services used by CLI and chat workflows."""
from contextlib import nullcontext
import hashlib
import uuid
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from domain.common import now, fail, require, url, domain, public_url
from domain.company_identity import normalize_country, normalize_domain, normalize_name
from domain.evidence_identity import content_hash, source_url_key
from services.evidence_service import evidence_record, validate_category, validate_criteria, validate_published_at
from workflow_events import record_transition
from approval_service import record_approval
from call_costs import record_usage
from providers.web import PageText, NoRedirect, fetch_html, search_rss
from providers.email import submit_smtp
from config.settings import load_settings


def row(db, sql, args=()):
    result = db.execute(sql, args).fetchone()
    if result is None:
        fail('记录不存在或状态不允许该操作')
    return result


def icp_create(db, data):
    for key in ('supplier', 'product', 'application', 'countries', 'industries', 'roles'):
        require(data.get(key), key)
    for key in ('countries', 'industries', 'roles'):
        if not isinstance(data[key], list) or not all(isinstance(x, str) and x.strip() for x in data[key]):
            fail(f'{key} 必须是非空字符串数组')
    company_types = data.get('company_types', ['manufacturer'])
    if not isinstance(company_types, list) or not company_types or any(
            not isinstance(value, str) or not value.strip() for value in company_types):
        fail('company_types 必须是非空字符串数组')
    capabilities = data.get('product_capabilities', [])
    if not isinstance(capabilities, list) or any(not isinstance(x, str) or not x.strip()
                                                  for x in capabilities):
        fail('product_capabilities 必须是字符串数组')
    criteria = data.get('icp_criteria', {})
    if not isinstance(criteria, dict) or set(criteria) - {'required', 'bonus', 'excluded'}:
        fail('icp_criteria 只能包含 required、bonus、excluded')
    for key in ('required', 'bonus', 'excluded'):
        values = criteria.get(key, [])
        if not isinstance(values, list) or any(not isinstance(x, str) or not x.strip()
                                               for x in values):
            fail(f'icp_criteria.{key} 必须是字符串数组')
    name = data['supplier'].strip()
    s = db.execute('SELECT id FROM suppliers WHERE name=?', (name,)).fetchone()
    sid = s['id'] if s else db.execute('INSERT INTO suppliers(name) VALUES(?)', (name,)).lastrowid
    version = db.execute('SELECT COALESCE(MAX(version),0)+1 FROM icp_profiles WHERE supplier_id=?', (sid,)).fetchone()[0]
    identifier = db.execute('INSERT INTO icp_profiles(supplier_id,version,data,created_at) VALUES(?,?,?,?)', (sid, version, json.dumps(data, ensure_ascii=False), now())).lastrowid
    db.commit()
    return {'icp_id': identifier, 'version': version, 'status': 'draft',
            'product_profile': {'product': data['product'], 'application': data['application']},
            'product_capabilities': capabilities,
            'market_profile': {'countries': data['countries'], 'industries': data['industries'],
                               'company_types': company_types},
            'target_role_profile': data['roles'],
            'icp_criteria': {key: criteria.get(key, []) for key in ('required', 'bonus', 'excluded')}}


def approve_icp(db, identifier, reviewer):
    rec = row(db, 'SELECT * FROM icp_profiles WHERE id=?', (identifier,))
    if rec['status'] != 'draft':
        fail('ICP 不是待审批状态')
    reviewer = require(reviewer, 'reviewer')
    with db:
        db.execute("UPDATE icp_profiles SET status='approved' WHERE id=?", (identifier,))
        record_transition(db, 'icp', identifier, 'draft', 'approved')
        record_approval(db, 'icp', identifier, 'approved', reviewer)
    return {'icp_id': identifier, 'status': 'approved'}


def add_evidence(db, company_id, item):
    source = url(item.get('source_url'))
    excerpt = require(item.get('excerpt'), 'excerpt').strip()
    status = item.get('status', 'observed')
    if status not in ('observed', 'inferred', 'unknown', 'contradicted'):
        fail('无效证据状态')
    if item.get('verification', 'unverified') != 'unverified':
        fail('证据只能通过 evidence-verify 人工核验')
    verification = 'unverified'
    confidence = item.get('confidence', 'low')
    if confidence not in ('low', 'medium', 'high'):
        fail('无效置信度')
    category = validate_category(item.get('evidence_category', 'other'))
    collected_at = now()
    published_at = validate_published_at(item.get('published_at'), collected_at)
    criteria = validate_criteria(db, company_id, item.get('related_icp_criteria', []))
    digest, source_key = content_hash(excerpt), source_url_key(source)
    source_type = item.get('source_type', 'public_web')
    existing = db.execute('''SELECT * FROM evidence_records WHERE company_id=?
        AND content_hash=? AND status=? AND source_type=? AND evidence_category=?
        ORDER BY id LIMIT 1''', (company_id, digest, status, source_type, category)).fetchone()
    if existing is None:
        db.execute('''INSERT OR IGNORE INTO evidence_records(company_id,claim,excerpt,
            source_url,source_type,published_at,collected_at,status,confidence,verification,
            evidence_category,content_hash,source_url_key)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''', (company_id, require(item.get('claim'), 'claim'),
            excerpt, source, source_type, published_at, collected_at,
            status, confidence, verification, category, digest, source_key))
        existing = row(db, '''SELECT * FROM evidence_records WHERE company_id=?
            AND source_url=? AND excerpt=? AND status=? AND source_type=?
            AND evidence_category=?''',
            (company_id, source, excerpt, status, source_type, category))
    record = existing
    for icp_id, key, value in criteria:
        db.execute('''INSERT OR IGNORE INTO evidence_icp_criteria
            (evidence_id,icp_id,criterion_key,criterion_value) VALUES(?,?,?,?)''',
            (record['id'], icp_id, key, value))
    return evidence_record(record, db)


def list_evidence(db, company_id, category=None):
    row(db, 'SELECT id FROM companies WHERE id=?', (company_id,))
    if category is None:
        records = db.execute('SELECT * FROM evidence_records WHERE company_id=? ORDER BY id',
                             (company_id,))
    else:
        records = db.execute('''SELECT * FROM evidence_records
            WHERE company_id=? AND evidence_category=? ORDER BY id''',
            (company_id, validate_category(category)))
    return [evidence_record(record, db) for record in records]


def verify_evidence(db, identifier, reviewer):
    e = row(db, 'SELECT status,verification FROM evidence_records WHERE id=?', (identifier,))
    if e['status'] != 'observed':
        fail('仅直接观察到的证据可核验；推断不等于事实')
    with db:
        db.execute("UPDATE evidence_records SET verification='verified' WHERE id=?", (identifier,))
        record_transition(db, 'evidence', identifier, e['verification'], 'verified')
        record_approval(db, 'evidence', identifier, 'verified', reviewer)
    return evidence_record(row(db, 'SELECT * FROM evidence_records WHERE id=?', (identifier,)), db)


def review_negative_evidence(db, identifier, reviewer):
    e = row(db, 'SELECT status,verification FROM evidence_records WHERE id=?', (identifier,))
    if e['status'] != 'contradicted':
        fail('仅明确矛盾或负面证据可执行负面核验')
    reviewer = require(reviewer, 'reviewer')
    with db:
        db.execute("UPDATE evidence_records SET verification='verified' WHERE id=?", (identifier,))
        record_transition(db, 'evidence', identifier, e['verification'], 'verified')
        record_approval(db, 'evidence', identifier, 'verified_negative', reviewer)
    return evidence_record(row(db, 'SELECT * FROM evidence_records WHERE id=?', (identifier,)), db)


def discover(db, icp_id, companies, *, _commit=True):
    rec = row(db, 'SELECT status FROM icp_profiles WHERE id=?', (icp_id,))
    if rec['status'] != 'approved':
        fail('ICP 必须先由人工审批')
    if not isinstance(companies, list):
        fail('候选企业输入必须是数组')
    results = []
    with db if _commit else nullcontext():
        for item in companies:
            website = url(item.get('website')).strip()
            source = url(item.get('source_url')).strip()
            name = normalize_name(item.get('name'))
            country = normalize_country(item.get('country'))
            host = domain(website)
            db.execute('''INSERT INTO company_master(name,country,website,domain,industry,description,created_at)
                VALUES(?,?,?,?,?,?,?) ON CONFLICT(domain) DO NOTHING''',
                (name, country, website, host, item.get('industry'), item.get('description'), now()))
            master = row(db, 'SELECT id FROM company_master WHERE domain=?', (host,))
            inserted = db.execute('''INSERT INTO companies(icp_id,name,country,website,domain,industry,description,created_at,master_company_id)
                VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(icp_id,domain) DO NOTHING''',
                (icp_id, name, country, website, host, item.get('industry'), item.get('description'), now(), master['id']))
            company = row(db, 'SELECT id,master_company_id FROM companies WHERE icp_id=? AND domain=?', (icp_id, host))
            if inserted.rowcount:
                record_transition(db, 'company', company['id'], None, 'discovered')
            if not db.execute("SELECT 1 FROM evidence_records WHERE company_id=? AND source_url=? AND source_type='discovery'", (company['id'], source)).fetchone():
                add_evidence(db, company['id'], {'claim': '公开来源提及此候选企业（尚未验证业务匹配）', 'excerpt': item.get('source_excerpt') or name, 'source_url': source, 'source_type': 'discovery', 'status': 'observed', 'confidence': 'low'})
            results.append({'company_id': company['id'], 'master_company_id': company['master_company_id'], 'domain': host, 'source_url': source})
    return results


def candidate_add(db, icp_id, data):
    row(db, 'SELECT id FROM icp_profiles WHERE id=?', (icp_id,))
    if not isinstance(data, dict):
        fail('候选企业输入必须是对象')
    name = normalize_name(data.get('name'))
    source = url(data.get('source_url')).strip()
    website = url(data['website']).strip() if data.get('website') else None
    country = normalize_country(data.get('country'))
    with db:
        inserted = db.execute('''INSERT INTO prospect_candidates
            (icp_id,name,website,country,industry,source_url,source_excerpt,created_at)
            VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(icp_id,name,source_url) DO NOTHING''',
            (icp_id, name, website, country, data.get('industry'), source,
             data.get('source_excerpt'), now()))
        candidate = row(db, '''SELECT id,status FROM prospect_candidates
            WHERE icp_id=? AND name=? AND source_url=?''', (icp_id, name, source))
        if inserted.rowcount:
            record_transition(db, 'candidate', candidate['id'], None, candidate['status'])
    return {'candidate_id': candidate['id'], 'status': candidate['status']}


def candidate_promote(db, candidate_id, verified_data, reviewer):
    reviewer = require(reviewer, 'reviewer').strip()
    candidate = row(db, 'SELECT * FROM prospect_candidates WHERE id=?', (candidate_id,))
    if candidate['status'] == 'promoted':
        company = row(db, 'SELECT master_company_id FROM companies WHERE id=?',
                      (candidate['promoted_company_id'],))
        return {'candidate_id': candidate_id, 'company_id': candidate['promoted_company_id'],
                'master_company_id': company['master_company_id'], 'status': 'promoted'}
    if not isinstance(verified_data, dict):
        fail('核实后的企业资料必须是对象')
    item = {key: verified_data.get(key) for key in
            ('name', 'website', 'country', 'industry', 'description')}
    item['source_url'] = candidate['source_url']
    item['source_excerpt'] = candidate['source_excerpt']
    with db:
        company = discover(db, candidate['icp_id'], [item], _commit=False)[0]
        updated = db.execute('''UPDATE prospect_candidates SET status='promoted',
            promoted_company_id=?,reviewer=?,reviewed_at=? WHERE id=? AND status='unverified' ''',
            (company['company_id'], reviewer, now(), candidate_id))
        if updated.rowcount != 1:
            fail('候选状态已改变，请重新读取后再晋升')
        record_transition(db, 'candidate', candidate_id, 'unverified', 'promoted')
        record_approval(db, 'candidate', candidate_id, 'promoted', reviewer)
    return {'candidate_id': candidate_id, **company, 'status': 'promoted'}


def fetch_company(db, company_id):
    company = row(db, 'SELECT * FROM companies WHERE id=?', (company_id,))
    website = public_url(company['website'])
    record_usage(db, provider='website_http', amount=None)
    final_url, text = fetch_html(website, company['domain'])
    # Store an excerpt as observed webpage text, never as an inferred buying signal.
    with db:
        add_evidence(db, company_id, {'claim': '官网页面公开文本（不等于采购意向）', 'excerpt': text[:500], 'source_url': final_url, 'source_type': 'official_website', 'confidence': 'medium'})
    return {'company_id': company_id, 'source_url': final_url, 'excerpt': text[:500], 'note': '未自动推断采购意向；请核验并补充有针对性的证据'}


def search_candidates(db, icp_id, limit):
    icp = row(db, 'SELECT * FROM icp_profiles WHERE id=?', (icp_id,))
    if icp['status'] != 'approved':
        fail('ICP 必须先由人工审批')
    if not 1 <= limit <= 50:
        fail('limit 必须在 1 至 50 之间')
    data = json.loads(icp['data'])
    terms = f'"{data["industries"][0]}" "{data["countries"][0]}" manufacturer company -dictionary -translation'
    record_usage(db, provider='bing_rss', amount=None)
    raw = search_rss(terms)
    root = ET.fromstring(raw)
    candidates = []
    for item in root.findall('.//item'):
        link = item.findtext('link')
        title = item.findtext('title')
        excerpt = item.findtext('description') or title
        if not link or not title:
            continue
        try:
            host = domain(link)
            if host == 'bing.com' or host.endswith('.bing.com') or host in ('linkedin.com', 'dictionary.cambridge.org', 'en.wikipedia.org') or host.startswith('dictionary.'):
                continue
        except ValueError:
            continue
        candidate = candidate_add(db, icp_id, {'name': title, 'source_url': link,
                                               'source_excerpt': excerpt})
        candidates.append({'candidate_id': candidate['candidate_id'], 'title': title,
                           'url': link, 'snippet': excerpt, 'status': 'unverified_search_hit'})
        if len(candidates) >= limit:
            break
    return {'query': terms, 'warning': '搜索结果仅存为未核实候选，不进入企业库。请核实公司身份、官网与来源后再晋升。', 'search_hits': candidates}


def assess(db, company_id, rules_path=None):
    from services.scoring import calculate_scores
    company = row(db, 'SELECT * FROM companies WHERE id=?', (company_id,))
    evidence = db.execute('SELECT * FROM evidence_records WHERE company_id=? ORDER BY id', (company_id,)).fetchall()
    verified_all = [e for e in evidence if e['status'] == 'observed' and e['verification'] == 'verified' and e['source_type'] != 'discovery']
    verified = list({e['content_hash'] or e['id']: e for e in verified_all}.values())
    scoring = calculate_scores(db, company_id, rules_path)
    score = scoring['icp_match_score']
    negatives = [e for e in evidence if e['status'] == 'contradicted'
                 and e['verification'] == 'verified' and e['source_type'] != 'discovery']
    recommendation = scoring['qualification_recommendation']['status']
    decision = ('rejected' if company['status'] == 'rejected' else
                'qualified' if company['status'] == 'qualified' and
                recommendation == 'qualified' else
                'pending_review' if recommendation == 'qualified' else 'researching')
    rationale = (f"ICP 匹配度={score}; 证据置信度={scoring['evidence_confidence']}; 已核验非发现证据={len(verified)}; "
                 f"已核验负面证据={len(negatives)}; 规则建议={scoring['qualification_recommendation']['status']}。"
                 + '；'.join(scoring['qualification_recommendation']['reasons']))
    with db:
        db.execute('UPDATE companies SET score=?,status=? WHERE id=?', (score, decision, company_id))
        record_transition(db, 'company', company_id, company['status'], decision)
        db.execute('INSERT INTO qualification_records(company_id,score,rationale,decision,created_at) VALUES(?,?,?,?,?)', (company_id, score, rationale, decision, now()))
    return {'company_id': company_id, 'icp_id': company['icp_id'], 'score': score,
            **scoring, 'decision': decision,
            'rationale': rationale, 'evidence_ids': [e['id'] for e in verified],
            'negative_evidence_ids': [e['id'] for e in negatives],
            'next_step': ('保留人工拒绝记录；如需重审请人工处理' if decision == 'rejected' else
                          '可准备人工审查的触达草稿' if decision == 'qualified' else
                          '人工审核资格' if decision == 'pending_review' else
                          '补充并核验非发现来源证据')}


def qualify(db, company_id, reviewer, decision, rules_path=None):
    from services.scoring import calculate_scores
    company = row(db, 'SELECT status,score FROM companies WHERE id=?', (company_id,))
    if company['status'] != 'pending_review':
        fail('仅待审核企业可人工确认资格')
    if decision not in ('qualified', 'rejected'):
        fail('decision 必须是 qualified 或 rejected')
    if decision == 'qualified' and calculate_scores(db, company_id, rules_path)[
            'qualification_recommendation']['status'] != 'qualified':
        fail('当前匹配度、证据置信度或必要条件不满足资格审批规则')
    with db:
        db.execute('UPDATE companies SET status=? WHERE id=?', (decision, company_id))
        record_transition(db, 'company', company_id, 'pending_review', decision)
        record_approval(db, 'qualification', company_id, decision, reviewer)
    return {'company_id': company_id, 'status': decision}


def contact(db, company_id, data):
    from services.contact_roles import classify_contact_role
    from services.suppression import suppression_reason
    row(db, 'SELECT id FROM companies WHERE id=?', (company_id,))
    source = url(data.get('source_url'))
    title = require(data.get('job_title'), 'job_title')
    email = data.get('email')
    if email is not None and (not isinstance(email, str) or not re.fullmatch(
            r'[^\s@]+@[^\s@]+\.[^\s@]+', email)):
        fail('邮箱格式无效')
    if suppression_reason(db, company_id, email):
        fail('企业或邮箱在抑制名单，不能新增开发联系人')
    collected_at = now()
    with db:
        identifier = db.execute('''INSERT INTO contacts
            (company_id,name,job_title,email,source_url,source_collected_at)
            VALUES(?,?,?,?,?,?)''', (company_id, data.get('name'), title, email,
                                    source, collected_at)).lastrowid
    return {'contact_id': identifier, 'verification': 'unverified',
            'source_url': source, 'source_collected_at': collected_at,
            **classify_contact_role(title),
            'note': '岗位不等于采购决策权限；发送前需人工核验地址及合规性'}


def verify_contact(db, identifier, reviewer):
    person = row(db, 'SELECT email,do_not_contact,verification FROM contacts WHERE id=?', (identifier,))
    if not person['email'] or person['do_not_contact']:
        fail('联系人无邮箱或已停止联系')
    with db:
        db.execute("UPDATE contacts SET verification='verified' WHERE id=?", (identifier,))
        record_transition(db, 'contact', identifier, person['verification'], 'verified')
        record_approval(db, 'contact', identifier, 'verified', reviewer)
    return {'contact_id': identifier, 'verification': 'verified', 'note': '人工核验记录不等于技术邮箱投递验证'}


def draft(db, company_id, contact_id, subject, body):
    from services.sales_state import start_sales_journey
    from services.suppression import suppression_reason
    company = row(db, 'SELECT * FROM companies WHERE id=?', (company_id,))
    if company['status'] != 'qualified':
        fail('只有人工确认资格的企业可以生成触达草稿')
    person = row(db, 'SELECT * FROM contacts WHERE id=? AND company_id=?', (contact_id, company_id))
    if suppression_reason(db, company_id, person['email']):
        fail('企业或邮箱在抑制名单，不能创建触达草稿')
    if person['do_not_contact']:
        fail('联系人已停止联系')
    with db:
        identifier = db.execute('INSERT INTO outreach_drafts(company_id,contact_id,subject,body,created_at) VALUES(?,?,?,?,?)', (company_id, contact_id, require(subject, 'subject'), require(body, 'body'), now())).lastrowid
        start_sales_journey(db, identifier, company_id, contact_id)
    return {'draft_id': identifier, 'status': 'pending', 'note': '正文由用户提供/审核，系统不自动编造企业事实'}


def approve_draft(db, identifier, reviewer):
    from services.sales_state import advance_sales
    item = row(db, '''SELECT d.*, c.do_not_contact, x.status AS company_status FROM outreach_drafts d JOIN contacts c ON c.id=d.contact_id JOIN companies x ON x.id=d.company_id WHERE d.id=?''', (identifier,))
    if item['status'] not in ('pending', 'approved') or item['do_not_contact'] or item['company_status'] != 'qualified':
        fail('草稿不可审批')
    digest = outreach_content_hash(item['subject'], item['body'])
    with db:
        db.execute("UPDATE outreach_drafts SET status='approved',approved_content_hash=? WHERE id=?",
                   (digest, identifier))
        if item['status'] == 'pending':
            record_transition(db, 'draft', identifier, 'pending', 'approved')
            advance_sales(db, identifier, 'approved', f'approved_by:{reviewer}')
        record_approval(db, 'outreach', identifier, 'approved', reviewer)
    return {'draft_id': identifier, 'status': 'approved', 'approval_hash': digest}


def outreach_content_hash(subject, body):
    payload = json.dumps([subject, body], ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def send(db, identifier, daily_limit, idempotency_key=None, conversation=None):
    from services.sales_state import advance_sales
    from services.send_control import is_stopped
    from services.suppression import suppression_reason
    key = idempotency_key if idempotency_key is not None else f'draft:{identifier}'
    if not isinstance(key, str) or not key.strip() or len(key) > 128:
        fail('无效发送幂等键')
    existing = db.execute('SELECT * FROM send_tasks WHERE draft_id=?',
                          (identifier,)).fetchone()
    if existing:
        if existing['idempotency_key'] != key:
            fail('该草稿已绑定不同发送幂等键')
        return {'draft_id': identifier, 'send_task_id': existing['task_id'],
                'idempotency_key': key, 'status': existing['status'],
                'duplicate': True, 'note': '读取已有发送任务；不会自动重试'}
    item = row(db, '''SELECT d.*, c.email, c.verification AS contact_verification, c.do_not_contact, x.status AS company_status FROM outreach_drafts d JOIN contacts c ON c.id=d.contact_id JOIN companies x ON x.id=d.company_id WHERE d.id=?''', (identifier,))
    if item['status'] != 'approved' or item['company_status'] != 'qualified' or item['do_not_contact'] or not item['email'] or item['contact_verification'] != 'verified':
        fail('发送条件未满足（审批、资格、邮箱或停止联系）')
    if suppression_reason(db, item['company_id'], item['email']):
        fail('企业或邮箱在抑制名单，不能发送')
    if not db.execute("SELECT 1 FROM approval_records WHERE object_type='outreach' AND object_id=? AND decision='approved'", (identifier,)).fetchone():
        fail('缺少人工审批记录')
    if not item['approved_content_hash'] or item['approved_content_hash'] != outreach_content_hash(item['subject'], item['body']):
        fail('邮件内容已改变或历史审批缺少快照，请重新审批')
    if type(daily_limit) is not int or daily_limit < 1:
        fail('每日发送上限必须为正整数')
    if load_settings().stop or is_stopped(db):
        fail('全局停止开关已启用')
    if conversation is not None:
        from services.integration_config import enabled_config
        enabled_config(db, conversation, 'smtp')
    task_id = str(uuid.uuid4())
    if db.in_transaction:
        fail('发送前必须先提交其他数据库操作')
    db.execute('BEGIN IMMEDIATE')
    try:
        if load_settings().stop or is_stopped(db):
            fail('全局停止开关已启用')
        if suppression_reason(db, item['company_id'], item['email']):
            fail('企业或邮箱在抑制名单，不能发送')
        concurrent = db.execute('SELECT * FROM send_tasks WHERE draft_id=?',
                                (identifier,)).fetchone()
        if concurrent:
            if concurrent['idempotency_key'] != key:
                fail('该草稿已绑定不同发送幂等键')
            db.commit()
            return {'draft_id': identifier, 'send_task_id': concurrent['task_id'],
                    'idempotency_key': key, 'status': concurrent['status'],
                    'duplicate': True, 'note': '读取已有发送任务；不会自动重试'}
        cutoff = datetime.now(timezone.utc).date().isoformat()
        reserved = db.execute('''SELECT COUNT(*) FROM send_tasks
            WHERE created_at>=? AND status IN ('sending','submitted','uncertain')''',
            (cutoff,)).fetchone()[0]
        legacy = db.execute('''SELECT COUNT(*) FROM email_activities a
            WHERE a.status='sent' AND a.created_at>=? AND NOT EXISTS(
                SELECT 1 FROM send_tasks t WHERE t.draft_id=a.draft_id)''',
            (cutoff,)).fetchone()[0]
        if reserved + legacy >= daily_limit:
            fail('已达到每日发送上限')
        if db.execute('SELECT 1 FROM send_tasks WHERE idempotency_key=?',
                      (key,)).fetchone():
            fail('发送幂等键已用于其他草稿')
        db.execute('''INSERT INTO send_tasks
            (task_id,draft_id,idempotency_key,status,recipient_email,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?)''', (task_id, identifier, key, 'sending',
                                       item['email'], now(), now()))
        advance_sales(db, identifier, 'sending')
        db.commit()
    except Exception:
        db.rollback()
        raise
    if load_settings().stop or is_stopped(db):
        with db:
            db.execute('UPDATE send_tasks SET status=?,error=?,updated_at=? WHERE task_id=?',
                       ('failed', 'global stop before SMTP', now(), task_id))
            advance_sales(db, identifier, 'suppressed', 'global_stop')
        fail('全局停止开关已启用；发送任务已停止')
    if suppression_reason(db, item['company_id'], item['email']):
        with db:
            db.execute('UPDATE send_tasks SET status=?,error=?,updated_at=? WHERE task_id=?',
                       ('failed', 'suppressed before SMTP', now(), task_id))
            advance_sales(db, identifier, 'suppressed', 'suppression_list')
        fail('企业或邮箱在抑制名单；发送任务已停止')
    try:
        if conversation is None:
            submit_smtp(db, item)
        else:
            submit_smtp(db, item, conversation=conversation)
    except Exception as exc:
        with db:
            db.execute('UPDATE send_tasks SET status=?,error=?,updated_at=? WHERE task_id=?',
                       ('uncertain', str(exc)[:500], now(), task_id))
        raise
    with db:
        db.execute('UPDATE send_tasks SET status=?,updated_at=? WHERE task_id=?',
                   ('submitted', now(), task_id))
        advance_sales(db, identifier, 'sent', 'smtp_accepted')
        advance_sales(db, identifier, 'awaiting_reply')
        db.execute("UPDATE outreach_drafts SET status='sent' WHERE id=?", (identifier,))
        record_transition(db, 'draft', identifier, 'approved', 'sent')
        db.execute('INSERT INTO email_activities(draft_id,status,detail,created_at) VALUES(?,?,?,?)', (identifier, 'sent', 'SMTP accepted; delivery not guaranteed', now()))
    return {'draft_id': identifier, 'send_task_id': task_id, 'idempotency_key': key,
            'status': 'submitted', 'duplicate': False,
            'note': 'SMTP 接受邮件，不代表实际送达'}


def feedback(db, company_id, event, note):
    from services.suppression import add_suppression
    row(db, 'SELECT id FROM companies WHERE id=?', (company_id,))
    if event not in ('reply_positive', 'reply_negative', 'opportunity', 'quote', 'won', 'lost', 'unsubscribe', 'bounce'):
        fail('无效反馈事件')
    with db:
        db.execute('INSERT INTO conversion_events(company_id,event,note,created_at) VALUES(?,?,?,?)', (company_id, event, note, now()))
        db.execute('INSERT INTO system_feedback(company_id,note,created_at) VALUES(?,?,?)', (company_id, f'{event}: {note}', now()))
        if event in ('unsubscribe', 'reply_negative', 'bounce'):
            db.execute('UPDATE contacts SET do_not_contact=1 WHERE company_id=?', (company_id,))
        if event == 'unsubscribe':
            add_suppression(db, 'company', str(company_id), 'unsubscribe',
                            f'feedback:{company_id}')
        if event == 'reply_positive':
            db.execute('INSERT INTO followup_tasks(company_id,note,created_at) VALUES(?,?,?)', (company_id, '人工处理正向回复并安排跟进', now()))
    return {'company_id': company_id, 'event': event, 'stopped': event in ('unsubscribe', 'reply_negative', 'bounce')}


def enrichment(db, company_id, provider, operation, cost, budget, approved):
    company = row(db, 'SELECT status,score FROM companies WHERE id=?', (company_id,))
    if company['status'] != 'qualified' or company['score'] < 60:
        fail('付费查询仅允许高匹配且已审核客户')
    if operation not in ('company', 'contact', 'email_verify') or cost < 0 or budget < 0:
        fail('无效查询类型或成本')
    max_budget = load_settings().max_provider_budget
    if max_budget is not None and cost > max_budget:
        fail('费用超出配置的 Provider 预算')
    if cost > budget or not require(approved, 'reviewer'):
        fail('费用超出预算或未获得人工审批')
    # No provider credentials or API adapter configured: record authorization, not a fictitious successful lookup.
    with db:
        record_approval(db, 'enrichment', company_id, 'approved', approved)
        db.execute('INSERT INTO data_source_logs(company_id,provider,operation,cost,result,created_at) VALUES(?,?,?,?,?,?)', (company_id, provider, operation, 0, 'authorized_not_executed', now()))
    return {'status': 'authorized_not_executed', 'estimated_cost': cost, 'actual_cost': 0, 'note': '尚未接入供应商 API，未执行付费查询'}


def report(db, company_id):
    from services.contact_roles import classify_contact_role
    from services.contact_email import email_status
    c = row(db, 'SELECT * FROM companies WHERE id=?', (company_id,))
    ev = list_evidence(db, company_id)
    people = [{**dict(x), **classify_contact_role(x['job_title']), **email_status(db, x)}
              for x in db.execute('SELECT * FROM contacts WHERE company_id=? ORDER BY id',
                                  (company_id,))]
    for person in people:
        person['email'] = person['email'] if person['verification'] == 'verified' else None
    return {'company': dict(c), 'evidence': ev, 'contacts': people, 'qualification': [dict(x) for x in db.execute('SELECT * FROM qualification_records WHERE company_id=?', (company_id,))], 'next_step': '可准备人工审查的触达草稿' if c['status'] == 'qualified' else '核实官网与业务证据，完成资格审批'}


def stats(db):
    counts = {name: db.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0] for name in ('companies', 'evidence_records', 'contacts', 'email_activities')}
    counts['qualified'] = db.execute("SELECT COUNT(*) FROM companies WHERE status='qualified'").fetchone()[0]
    counts['sent'] = db.execute("SELECT COUNT(*) FROM email_activities WHERE status='sent'").fetchone()[0]
    counts['positive_replies'] = db.execute("SELECT COUNT(*) FROM conversion_events WHERE event='reply_positive'").fetchone()[0]
    counts['opportunities'] = db.execute("SELECT COUNT(DISTINCT company_id) FROM conversion_events WHERE event='opportunity'").fetchone()[0]
    counts['spent'] = db.execute('SELECT COALESCE(SUM(amount),0) FROM cost_records').fetchone()[0]
    counts['reply_rate'] = round(counts['positive_replies'] / counts['sent'], 4) if counts['sent'] else None
    counts['source_breakdown'] = [dict(x) for x in db.execute('SELECT source_type,COUNT(*) AS count FROM evidence_records GROUP BY source_type')]
    counts['optimization_suggestion'] = '样本不足时仅提供建议，不自动修改 ICP；人工复核失效原因和各来源有效客户占比。'
    return counts
