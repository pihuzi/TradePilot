"""Shared validation and identity helpers."""
import ipaddress
import socket
import urllib.parse
from datetime import datetime, timezone
from domain.company_identity import normalize_domain


def now():
    return datetime.now(timezone.utc).isoformat()


def fail(message):
    raise ValueError(message)


def require(value, label):
    if not value or (isinstance(value, str) and not value.strip()):
        fail(f"缺少必填字段: {label}")
    return value


def url(value):
    p = urllib.parse.urlparse(require(value, 'source_url'))
    if p.scheme not in ('http', 'https') or not p.hostname:
        fail('URL 必须为有效的 http(s) 地址')
    return value


def domain(value):
    return normalize_domain(url(value))


def public_url(value):
    value = url(value)
    host = urllib.parse.urlparse(value).hostname
    if host in ('localhost',) or host.endswith('.local'):
        fail('拒绝访问本地地址')
    try:
        addresses = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        fail(f'域名无法解析: {exc}')
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        fail('拒绝访问非公网地址')
    return value
