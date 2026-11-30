"""Stable keys for repeated collection of the same public evidence."""
import hashlib
import unicodedata
import urllib.parse

from domain.company_identity import normalize_domain


def content_hash(excerpt):
    normalized = ' '.join(unicodedata.normalize('NFKC', excerpt).split()).casefold()
    return hashlib.sha256(normalized.encode('utf-8')).hexdigest()


def source_url_key(source_url):
    parsed = urllib.parse.urlsplit(source_url.strip())
    if not parsed.hostname:
        return source_url.strip()
    host = normalize_domain('https://' + parsed.hostname)
    port = parsed.port
    if port and not ((parsed.scheme.lower() == 'http' and port == 80) or
                     (parsed.scheme.lower() == 'https' and port == 443)):
        host += f':{port}'
    query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    query = sorted((key, value) for key, value in query
                   if not key.casefold().startswith('utm_') and
                   key.casefold() not in ('fbclid', 'gclid'))
    path = parsed.path.rstrip('/') or '/'
    return urllib.parse.urlunsplit((parsed.scheme.lower(), host, path,
                                  urllib.parse.urlencode(query), ''))
