"""Conservative, deterministic company identity normalization."""
import unicodedata
import urllib.parse


def normalize_name(value):
    if not isinstance(value, str):
        raise ValueError('企业名称必须是文字')
    name = ' '.join(unicodedata.normalize('NFKC', value).split())
    if not name:
        raise ValueError('缺少必填字段: name')
    return name


def normalize_country(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError('国家必须是文字')
    country = ' '.join(unicodedata.normalize('NFKC', value).split())
    return country.upper() if len(country) == 2 else country or None


def normalize_domain(website):
    host = urllib.parse.urlsplit(website.strip()).hostname
    if not host:
        raise ValueError('官网缺少域名')
    host = unicodedata.normalize('NFKC', host).rstrip('.').casefold()
    if host.startswith('www.'):
        host = host[4:]
    try:
        return host.encode('idna').decode('ascii')
    except UnicodeError as exc:
        raise ValueError('官网域名无效') from exc
