"""Bounded multi-page website research that stores unverified page evidence."""

from html.parser import HTMLParser
import re
import urllib.request

from domain.common import public_url
from providers.web import NoRedirect
from providers.page_discovery import discover_pages
from services import core

PAGE_RULES = (
    (('product', 'solution'), 'product'),
    (('application', 'industr', 'market'), 'industry'),
    (('manufactur', 'process', 'facility'), 'process'),
    (('equipment', 'machine'), 'equipment'),
    (('procurement', 'supplier'), 'procurement'),
    (('career', 'job'), 'hiring'),
)


class PageContent(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.links = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'nav', 'footer'):
            self.skip += 1
        if tag == 'a' and not self.skip:
            self.links.extend(value for key, value in attrs if key == 'href' and value)

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'nav', 'footer') and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.text.append(data.strip())


def fetch_research_page(url):
    public_url(url)
    request = urllib.request.Request(url, headers={'User-Agent': 'TradePilot/1.0 (+research)'})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=12) as response:
        if 'html' not in response.headers.get('Content-Type', '').lower():
            raise ValueError('研究页面不是 HTML')
        return response.read(500_000).decode('utf-8', errors='replace')


def _category(url):
    path = urllib.parse.urlsplit(url).path.casefold()
    for terms, category in PAGE_RULES:
        if any(term in path for term in terms):
            return category
    return 'other'


def research_website(db, company_id, *, fetcher=None, max_pages=6):
    if not isinstance(max_pages, int) or not 1 <= max_pages <= 10:
        raise ValueError('max_pages 必须在 1 至 10 之间')
    company = core.row(db, 'SELECT website,domain FROM companies WHERE id=?', (company_id,))
    root = company['website']
    fetch = fetcher or fetch_research_page
    pages = []
    negatives = []
    signals = []
    for discovered in discover_pages(root, fetch, max_pages=max_pages):
        current, html = discovered['url'], discovered['html']
        parsed = PageContent()
        parsed.feed(html)
        excerpt = re.sub(r'\s+', ' ', ' '.join(parsed.text)).strip()[:500]
        category = _category(current)
        page = {'url': current, 'category': category, 'excerpt': excerpt}
        pages.append(page)
        if category != 'other' and excerpt:
            with db:
                core.add_evidence(db, company_id, {'claim': f'官网 {category} 页面公开文本',
                    'excerpt': excerpt, 'source_url': current,
                    'source_type': 'official_website', 'evidence_category': category,
                    'status': 'observed', 'confidence': 'low'})
                if category == 'product' and re.search(r'\b(?:do not manufacture|does not manufacture|no longer produce)\b', excerpt, re.I):
                    negative = core.add_evidence(db, company_id, {
                        'claim': '官网明确否认制造或生产相关产品', 'excerpt': excerpt,
                        'source_url': current, 'source_type': 'official_website',
                        'evidence_category': 'product', 'status': 'contradicted',
                        'confidence': 'low'})
                    negatives.append({'evidence_id': negative['evidence_id'], 'source_url': current})
            if category == 'hiring':
                signals.append({'type': 'hiring_page', 'source_url': current,
                                'interpretation': '招聘页面是研究线索，不证明采购意向'})
    assessment = core.assess(db, company_id)
    return {'company_id': company_id, 'pages': pages,
            'qualification': assessment,
            'negative_evidence': negatives, 'signals': signals,
            'unknowns': ['页面文本尚未人工核验；未发现的信息保持未知'],
            'next_step': assessment['next_step']}
