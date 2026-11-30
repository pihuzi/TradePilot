"""Classify company web pages from URL path and prominent page text."""

from html.parser import HTMLParser
from urllib.parse import urlsplit

RULES = (
    (('about', 'company', 'who-we-are'), 'about', 'other'),
    (('product', 'solution'), 'product', 'product'),
    (('service',), 'service', 'other'),
    (('application',), 'application', 'industry'),
    (('industr', 'market'), 'industry', 'industry'),
    (('manufactur', 'facilit', 'process'), 'manufacturing', 'process'),
    (('equipment', 'machine'), 'equipment', 'equipment'),
    (('news', 'project'), 'news', 'other'),
    (('career', 'job'), 'careers', 'hiring'),
    (('procurement', 'supplier'), 'procurement', 'procurement'),
)


class _Heading(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ('title', 'h1'):
            self.depth += 1

    def handle_endtag(self, tag):
        if tag in ('title', 'h1') and self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if self.depth and data.strip():
            self.parts.append(data.strip())


def classify_page(url: str, html: str) -> dict:
    path = urlsplit(url).path.casefold()
    for terms, page_type, category in RULES:
        if any(term in path for term in terms):
            return {'page_type': page_type, 'evidence_category': category}
    heading = _Heading()
    heading.feed(html[:100_000])
    prominent = ' '.join(heading.parts).casefold()
    for terms, page_type, category in RULES:
        if any(term in prominent for term in terms):
            return {'page_type': page_type, 'evidence_category': category}
    return {'page_type': 'unknown', 'evidence_category': 'other'}
