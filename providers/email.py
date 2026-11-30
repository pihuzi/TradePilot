"""SMTP transport; authorization and state checks stay in the service."""
import os
import smtplib
import ssl
from email.message import EmailMessage

from call_costs import record_usage
from domain.common import require


def submit_smtp(db, item):
    for key in ('SMTP_HOST', 'SMTP_FROM'):
        require(os.environ.get(key), key)
    msg = EmailMessage()
    msg['From'] = os.environ['SMTP_FROM']
    msg['To'] = item['email']
    msg['Subject'] = item['subject']
    msg.set_content(item['body'])
    host = os.environ['SMTP_HOST']
    port = int(os.environ.get('SMTP_PORT', '465'))
    with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=20) as smtp:
        if os.environ.get('SMTP_USER'):
            smtp.login(os.environ['SMTP_USER'], require(os.environ.get('SMTP_PASSWORD'), 'SMTP_PASSWORD'))
        record_usage(db, provider='smtp', amount=None)
        smtp.send_message(msg)
