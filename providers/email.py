"""SMTP transport; authorization and state checks stay in the service."""
import smtplib
import ssl
from email.message import EmailMessage

from call_costs import record_usage
from domain.common import require
from config.settings import load_settings
from services.integration_config import enabled_config, read_secret


def submit_smtp(db, item, conversation=None):
    if conversation is not None:
        config = enabled_config(db, conversation, 'smtp')
        host, port, sender, user = (config['host'], config['port'],
                                   config['from'], config['user'])
        password = read_secret(conversation, 'smtp')
    else:
        settings = load_settings()
        host, port, sender, user = (require(settings.smtp_host, 'SMTP_HOST'),
                                   settings.smtp_port, require(settings.smtp_from, 'SMTP_FROM'),
                                   settings.smtp_user)
        password = settings.smtp_password
    msg = EmailMessage()
    msg['From'] = sender
    msg['To'] = item['email']
    msg['Subject'] = item['subject']
    msg.set_content(item['body'])
    try:
        with smtplib.SMTP_SSL(host, port,
                              context=ssl.create_default_context(), timeout=20) as smtp:
            if user:
                smtp.login(user, require(password, 'SMTP_PASSWORD'))
            record_usage(db, provider='smtp', amount=None)
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException):
        if conversation is not None:
            raise ValueError('SMTP 提交失败；请检查已确认的邮箱配置和发送任务状态') from None
        raise
