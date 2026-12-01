"""Authorized mailbox retrieval boundary for local, IMAP and API adapters."""

from abc import ABC, abstractmethod

from approval_service import record_approval
from services.replies import import_reply


class MailboxProvider(ABC):
    name = 'mailbox'

    @abstractmethod
    def fetch(self, mailbox, limit):
        """Return raw reply dictionaries with stable message IDs."""


class LocalMailboxProvider(MailboxProvider):
    name = 'local_mailbox'

    def __init__(self, items):
        if not isinstance(items, list):
            raise ValueError('邮箱导出 items 必须是数组')
        self.items = items

    def fetch(self, mailbox, limit):
        return self.items[:limit]


class AdapterMailboxProvider(MailboxProvider):
    def __init__(self, name, adapter):
        self.name = name
        self.adapter = adapter

    def fetch(self, mailbox, limit):
        if self.adapter is None:
            raise ValueError(f'{self.name} 收件 Provider 未配置')
        return self.adapter.fetch(mailbox, limit)


_FACTORIES = {
    'local_mailbox': lambda source: LocalMailboxProvider(source.get('items')),
    'imap': lambda source: AdapterMailboxProvider('imap', None),
    'api': lambda source: AdapterMailboxProvider('api', None),
}


def register_mailbox_provider(name, factory):
    if not isinstance(name, str) or not name.strip() or not callable(factory):
        raise ValueError('无效邮箱 Provider 注册')
    _FACTORIES[name] = factory


def create_mailbox_provider(source):
    if not isinstance(source, dict) or source.get('kind') not in _FACTORIES:
        raise ValueError('未知邮箱 Provider')
    provider = _FACTORIES[source['kind']](source)
    if not isinstance(provider, MailboxProvider):
        raise ValueError('邮箱 Provider 必须实现统一接口')
    return provider


def sync_mailbox(db, company_id, source, limit=50):
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('收件上限必须在 1 至 100 之间')
    if db.execute('SELECT 1 FROM companies WHERE id=?', (company_id,)).fetchone() is None:
        raise ValueError('企业不存在')
    if not isinstance(source, dict):
        raise ValueError('邮箱来源必须是对象')
    mailbox, reviewer = source.get('mailbox'), source.get('authorized_by')
    if not isinstance(mailbox, str) or not mailbox.strip():
        raise ValueError('需要授权邮箱地址')
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError('需要邮箱访问授权人')
    provider = create_mailbox_provider(source)
    items = provider.fetch(mailbox.strip(), limit)
    if not isinstance(items, list):
        raise ValueError('邮箱 Provider 必须返回数组')
    imported = duplicates = 0
    replies = []
    for item in items[:limit]:
        if not isinstance(item, dict):
            raise ValueError('邮箱消息必须是对象')
        result = import_reply(db, {**item, 'company_id': company_id,
                                   'source_provider': provider.name})
        replies.append(result)
        duplicates += int(result['duplicate'])
        imported += int(not result['duplicate'])
    with db:
        record_approval(db, 'mailbox_sync', company_id, 'authorized', reviewer)
    return {'company_id': company_id, 'mailbox': mailbox.strip(),
            'provider': provider.name, 'imported': imported,
            'duplicates': duplicates, 'replies': replies}
