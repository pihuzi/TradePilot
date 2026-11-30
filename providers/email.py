"""SMTP transport; authorization and state checks stay in the service."""
import smtplib
import ssl
from email.message import EmailMessage

from call_costs import record_usage
from domain.common import require
from config.settings import load_settings


def submit_smtp(db, item):
    settings = load_settings()
    require(settings.smtp_host, 'SMTP_HOST')
    require(settings.smtp_from, 'SMTP_FROM')
    msg = EmailMessage()
    msg['From'] = settings.smtp_from
    msg['To'] = item['email']
    msg['Subject'] = item['subject']
    msg.set_content(item['body'])
    with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port,
                          context=ssl.create_default_context(), timeout=20) as smtp:
        if settings.smtp_user:
            smtp.login(settings.smtp_user, require(settings.smtp_password, 'SMTP_PASSWORD'))
        record_usage(db, provider='smtp', amount=None)
        smtp.send_message(msg)
