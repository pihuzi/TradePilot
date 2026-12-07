"""Replaceable contact enrichment boundary; never auto-verifies candidates."""

from abc import ABC, abstractmethod
import json
import re
from urllib.parse import urlparse, urlencode
from urllib.request import Request
import urllib.request

from domain.common import url, require
from call_costs import record_usage
from services.contact_roles import classify_contact_role
from task_runtime import now
from services.integration_config import read_secret, reserve_call


class ContactProvider(ABC):
    name = 'contact_provider'

    @abstractmethod
    def enrich(self, company, limit):
        """Return candidate dictionaries with original source URLs."""


class LocalContactProvider(ContactProvider):
    name = 'local_contacts'

    def __init__(self, items):
        if not isinstance(items, list):
            raise ValueError('联系人 Provider items 必须为数组')
        self.items = items

    def enrich(self, company, limit):
        return self.items[:limit]


class AdapterContactProvider(ContactProvider):
    def __init__(self, name, adapter):
        self.name = name
        self.adapter = adapter

    def enrich(self, company, limit):
        if self.adapter is None:
            raise ValueError(f'{self.name} 联系人补全适配器未配置')
        return self.adapter.enrich(company, limit)


class LiveContactAdapter:
    """Apollo people search and Hunter domain search; results remain unverified."""

    def __init__(self, db, conversation, name, key):
        self.db, self.conversation = db, conversation
        self.name, self.key = name, key

    def enrich(self, company, limit):
        domain = urlparse(company['website']).hostname
        if not domain:
            raise ValueError('企业官网域名缺失')
        if self.name == 'hunter':
            endpoint = 'https://api.hunter.io/v2/domain-search?' + urlencode({
                'domain': domain, 'limit': limit, 'api_key': self.key})
            request = Request(endpoint, headers={'Accept': 'application/json'})
        else:
            request = Request('https://api.apollo.io/api/v1/mixed_people/api_search',
                data=json.dumps({'q_organization_domains_list': [domain],
                                 'page': 1, 'per_page': limit}).encode('utf-8'),
                headers={'Content-Type': 'application/json', 'X-Api-Key': self.key})
        reserve_call(self.db, self.conversation, self.name)
        record_usage(self.db, provider=self.name, amount=None)
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                data = json.loads(response.read())
        except Exception as exc:
            # HTTP errors may contain the Hunter query-string key; never persist them.
            raise ValueError(f'{self.name} 请求失败；请核对服务授权及配置') from None
        if self.name == 'hunter':
            people = data.get('data', {}).get('emails', [])
            return [{'name': ' '.join(filter(None, (person.get('first_name'), person.get('last_name')))),
                    'job_title': person.get('position'), 'email': person.get('value'),
                    'source_url': next((source.get('uri') for source in person.get('sources', [])
                                        if source.get('uri')), None)}
                    for person in people if person.get('position') and person.get('sources')]
        people = data.get('people', [])
        return [{'name': ' '.join(filter(None, (person.get('first_name'), person.get('last_name')))),
                 'job_title': person.get('title'), 'email': person.get('email'),
                 'source_url': person.get('linkedin_url')}
                for person in people if person.get('title') and person.get('linkedin_url')]


_FACTORIES = {'local_contacts': lambda source: LocalContactProvider(source.get('items')),
              'apollo': lambda source: AdapterContactProvider('apollo', None),
              'hunter': lambda source: AdapterContactProvider('hunter', None)}


def register_contact_provider(name, factory):
    if not isinstance(name, str) or not name.strip() or not callable(factory):
        raise ValueError('无效联系人 Provider 注册')
    _FACTORIES[name] = factory


def create_contact_provider(source, db=None):
    if not isinstance(source, dict) or source.get('kind') not in _FACTORIES:
        raise ValueError('未知联系人 Provider')
    kind = source['kind']
    if kind in ('apollo', 'hunter') and source.get('conversation'):
        if db is None:
            raise ValueError('需要数据库连接核对授权')
        conversation = source['conversation']
        provider = AdapterContactProvider(kind, LiveContactAdapter(
            db, conversation, kind, read_secret(conversation, kind)))
    else:
        provider = _FACTORIES[kind](source)
    if not isinstance(provider, ContactProvider):
        raise ValueError('联系人 Provider 必须实现统一接口')
    return provider


def enrich_contacts(db, company_id, source, limit=10):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError('limit 必须在 1 至 50 之间')
    company = db.execute('SELECT * FROM companies WHERE id=?', (company_id,)).fetchone()
    if company is None:
        raise ValueError('企业不存在')
    provider = create_contact_provider(source, db)
    items = provider.enrich(dict(company), limit)
    if not isinstance(items, list):
        raise ValueError('联系人 Provider 必须返回数组')
    candidates = []
    for item in items[:limit]:
        if not isinstance(item, dict):
            raise ValueError('联系人候选必须为对象')
        title = require(item.get('job_title'), 'job_title').strip()
        source_url = url(item.get('source_url'))
        email = item.get('email')
        if email is not None and (not isinstance(email, str) or not re.fullmatch(
                r'[^\s@]+@[^\s@]+\.[^\s@]+', email)):
            raise ValueError('联系人邮箱格式无效')
        candidates.append({'name': item.get('name'), 'job_title': title, 'email': email,
            'source_url': source_url, 'source_collected_at': now(),
            'provider': provider.name, **classify_contact_role(title),
            'email_source_status': 'unverified',
            'email_format_status': 'valid' if email else 'missing',
            'email_delivery_status': 'unknown'})
    return {'company_id': company_id, 'provider': provider.name, 'candidates': candidates,
            'next_step': '核实候选身份与来源后，用 contact-add 保存，再人工核验邮箱来源'}
