"""Per-conversation opt-in configuration; credentials never enter SQLite."""
import hashlib
import json
import os
from pathlib import Path


SERVICES = frozenset({'apollo', 'hunter', 'imap', 'smtp'})


def _path(conversation, service, pending=False):
    if service not in SERVICES or not isinstance(conversation, str) or not conversation:
        raise ValueError('无效服务或会话')
    directory = Path(os.environ.get('TRADEPILOT_SECRETS_DIR', '.tradepilot-secrets'))
    name = hashlib.sha256(conversation.encode('utf-8')).hexdigest()
    return directory / f'{name}.{service}.secret{ ".pending" if pending else ""}'


def save_secret(conversation, service, value, pending=False):
    if not isinstance(value, str) or not value.strip() or len(value) > 4096:
        raise ValueError('需要有效的密钥或应用密码')
    path = _path(conversation, service, pending)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(value.strip())
    except Exception:
        os.close(fd)
        raise


def read_secret(conversation, service):
    path = _path(conversation, service)
    if not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError(f'{service} 凭据未配置或权限不安全')
    return path.read_text(encoding='utf-8')


def delete_secret(conversation, service, pending=False):
    _path(conversation, service, pending).unlink(missing_ok=True)


def activate_secret(conversation, service):
    pending = _path(conversation, service, True)
    if not pending.is_file() or pending.stat().st_mode & 0o077:
        raise ValueError('待确认凭据不存在或权限不安全')
    pending.replace(_path(conversation, service))


def enabled_config(db, conversation, service):
    if service not in SERVICES:
        raise ValueError('不支持的外部服务')
    row = db.execute('SELECT state FROM chat_runs WHERE conversation=?', (conversation,)).fetchone()
    state = json.loads(row['state']) if row else {}
    config = state.get('integrations', {}).get(service)
    if not isinstance(config, dict) or not config.get('enabled'):
        raise ValueError(f'{service} 尚未由该会话明确启用')
    read_secret(conversation, service)
    return config


def reserve_call(db, conversation, service):
    config = enabled_config(db, conversation, service)
    if service not in ('apollo', 'hunter'):
        raise ValueError('该服务不支持联系人查询')
    max_calls = config['max_calls']
    with db:
        db.execute('''CREATE TABLE IF NOT EXISTS integration_calls (
            conversation TEXT NOT NULL, service TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(conversation, service))''')
        db.execute('INSERT OR IGNORE INTO integration_calls(conversation,service) VALUES(?,?)',
                   (conversation, service))
        updated = db.execute('''UPDATE integration_calls SET used=used+1
            WHERE conversation=? AND service=? AND used<?''',
            (conversation, service, max_calls)).rowcount
        if not updated:
            raise ValueError(f'{service} 已达到用户批准的调用次数上限')
    return config
