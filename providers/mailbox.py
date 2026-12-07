"""Authorized mailbox retrieval boundary for local, IMAP and API adapters."""

from abc import ABC, abstractmethod
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
import imaplib

from approval_service import record_approval
from services.replies import import_reply
from services.integration_config import enabled_config, read_secret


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


class IMAPMailboxAdapter:
    def __init__(self, config, password):
        self.config, self.password = config, password

    def fetch(self, mailbox, limit):
        try:
            with imaplib.IMAP4_SSL(self.config['host'], self.config['port'], timeout=20) as client:
                client.login(self.config['user'], self.password)
                status, _ = client.select('INBOX', readonly=True)
                if status != 'OK':
                    raise ValueError('无法读取收件箱')
                status, result = client.search(None, 'ALL')
                if status != 'OK':
                    raise ValueError('无法检索收件箱')
                messages = []
                for uid in result[0].split()[-limit:]:
                    status, response = client.fetch(uid, '(RFC822)')
                    if status != 'OK':
                        continue
                    raw = next((part[1] for part in response if isinstance(part, tuple)
                                and isinstance(part[1], bytes)), None)
                    if raw is None:
                        continue
                    try:
                        message = BytesParser(policy=policy.default).parsebytes(raw)
                        message_id = str(message.get('Message-ID', '')).strip()
                        sender = parseaddr(str(message.get('From', '')))[1]
                        if not message_id or not sender:
                            continue
                        body_part = message.get_body(preferencelist=('plain',))
                        body = body_part.get_content() if body_part else ''
                        received = parsedate_to_datetime(str(message.get('Date'))).isoformat()
                    except (TypeError, ValueError, AttributeError):
                        continue
                    messages.append({'message_id': message_id, 'from_email': sender,
                                     'subject': str(message.get('Subject', '')),
                                     'body': body, 'received_at': received})
                return messages
        except Exception:
            # IMAP exception strings may echo account details or credentials.
            raise ValueError('IMAP 读取失败；请核对邮箱授权和连接参数') from None


_FACTORIES = {
    'local_mailbox': lambda source: LocalMailboxProvider(source.get('items')),
    'imap': lambda source: AdapterMailboxProvider('imap', None),
    'api': lambda source: AdapterMailboxProvider('api', None),
}


def register_mailbox_provider(name, factory):
    if not isinstance(name, str) or not name.strip() or not callable(factory):
        raise ValueError('无效邮箱 Provider 注册')
    _FACTORIES[name] = factory


def create_mailbox_provider(source, db=None):
    if not isinstance(source, dict) or source.get('kind') not in _FACTORIES:
        raise ValueError('未知邮箱 Provider')
    if source['kind'] == 'imap' and source.get('conversation'):
        if db is None:
            raise ValueError('需要数据库连接核对邮箱授权')
        conversation = source['conversation']
        config = enabled_config(db, conversation, 'imap')
        if (source.get('mailbox') != config['mailbox'] or
                source.get('authorized_by') != config['authorized_by']):
            raise ValueError('邮箱或授权人与已确认配置不匹配')
        provider = AdapterMailboxProvider('imap', IMAPMailboxAdapter(
            config, read_secret(conversation, 'imap')))
    else:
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
    provider = create_mailbox_provider(source, db)
    items = provider.fetch(mailbox.strip(), limit)
    if not isinstance(items, list):
        raise ValueError('邮箱 Provider 必须返回数组')
    imported = duplicates = skipped_unrelated = 0
    replies = []
    for item in items[:limit]:
        if not isinstance(item, dict):
            raise ValueError('邮箱消息必须是对象')
        if provider.name == 'imap' and not db.execute('''SELECT 1 FROM contacts
            WHERE company_id=? AND lower(email)=lower(?)''',
            (company_id, item.get('from_email'))).fetchone():
            skipped_unrelated += 1
            continue
        result = import_reply(db, {**item, 'company_id': company_id,
                                   'source_provider': provider.name})
        replies.append(result)
        duplicates += int(result['duplicate'])
        imported += int(not result['duplicate'])
    with db:
        record_approval(db, 'mailbox_sync', company_id, 'authorized', reviewer)
    return {'company_id': company_id, 'mailbox': mailbox.strip(),
            'provider': provider.name, 'imported': imported,
            'duplicates': duplicates, 'skipped_unrelated': skipped_unrelated,
            'replies': replies}
