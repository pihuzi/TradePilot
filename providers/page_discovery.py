"""Find bounded, relevant same-domain pages from a company homepage."""

from collections import deque
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit

from domain.company_identity import normalize_domain

PAGE_PATHS = ('about', 'company', 'product', 'solution', 'service', 'application',
              'industr', 'manufactur', 'facilit', 'equipment', 'machine',
              'news', 'project', 'career', 'job', 'procurement', 'supplier')


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.links.extend(value for key, value in attrs
                              if key == 'href' and value)


def discover_pages(homepage, fetcher, *, max_pages=6, max_depth=2):
    """Yield fetched HTML and depth, following relevant links within one domain."""
    if (not isinstance(max_pages, int) or isinstance(max_pages, bool)
            or not 1 <= max_pages <= 10):
        raise ValueError('max_pages 必须在 1 至 10 之间')
    if (not isinstance(max_depth, int) or isinstance(max_depth, bool)
            or not 0 <= max_depth <= 3):
        raise ValueError('max_depth 必须在 0 至 3 之间')
    expected_domain = normalize_domain(homepage)
    queue = deque([(urldefrag(homepage).url, 0)])
    seen = set()
    while queue and len(seen) < max_pages:
        current, depth = queue.popleft()
        if current in seen:
            continue
        seen.add(current)
        html = fetcher(current)
        if not isinstance(html, str) or len(html.encode('utf-8')) > 500_000:
            raise ValueError('页面内容无效或超过大小上限')
        yield {'url': current, 'html': html, 'depth': depth}
        if depth >= max_depth:
            continue
        parser = _Links()
        parser.feed(html)
        for href in parser.links[:100]:
            target = urldefrag(urljoin(current, href)).url
            parsed = urlsplit(target)
            if parsed.scheme not in ('http', 'https') or not parsed.hostname:
                continue
            if normalize_domain(target) != expected_domain:
                continue
            if not any(word in parsed.path.casefold() for word in PAGE_PATHS):
                continue
            if target not in seen and all(target != queued for queued, _ in queue):
                queue.append((target, depth + 1))
