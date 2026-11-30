"""Conservative extraction of explicit list items from classified pages."""

from html.parser import HTMLParser

FIELD_BY_PAGE = {
    'product': 'products', 'service': 'services',
    'manufacturing': 'processes', 'equipment': 'equipment',
    'industry': 'industries', 'application': 'industries',
}


class _ListItems(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.item = None
        self.items = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'nav', 'footer'):
            self.skip += 1
        if tag == 'li' and not self.skip:
            self.item = []

    def handle_endtag(self, tag):
        if tag == 'li' and self.item is not None:
            value = ' '.join(' '.join(self.item).split())
            if value and len(value) <= 200:
                self.items.append(value)
            self.item = None
        if tag in ('script', 'style', 'nav', 'footer') and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if self.item is not None and not self.skip and data.strip():
            self.item.append(data.strip())


def extract_company_profile(pages: list[dict], *, country=None) -> dict:
    """Return explicit website statements; do not infer absent attributes."""
    profile = {key: [] for key in ('products', 'services', 'processes',
                                   'equipment', 'industries')}
    seen = {key: set() for key in profile}
    for page in pages:
        field = FIELD_BY_PAGE.get(page['page_type'])
        if not field:
            continue
        parser = _ListItems()
        parser.feed(page['html'][:500_000])
        for value in parser.items:
            if value.casefold() in seen[field]:
                continue
            seen[field].add(value.casefold())
            profile[field].append({'value': value, 'source_url': page['url'],
                                   'excerpt': value, 'status': 'observed_unverified'})
    profile['country'] = ({'value': country, 'source': 'company_record',
                           'status': 'unverified'} if country else None)
    return profile
