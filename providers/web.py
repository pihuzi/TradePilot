"""Bounded public web reads for research and candidate search."""
import re
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from domain.common import domain, fail, public_url


class PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'nav', 'footer'):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'nav', 'footer') and self.skip:
            self.skip -= 1

    def handle_data(self, text):
        if not self.skip and text.strip():
            self.parts.append(text.strip())


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        fail('自动重定向已禁用，请人工核验目标地址')


def fetch_html(website, expected_domain):
    request = urllib.request.Request(website, headers={'User-Agent': 'TradePilot/1.0 (+evidence research)'})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=12) as response:
        final_url = response.geturl()
        public_url(final_url)
        if domain(final_url) != expected_domain:
            fail('官网重定向到其他域名，请人工核实')
        if 'html' not in response.headers.get('Content-Type', '').lower():
            fail('官网返回非 HTML 内容')
        content = response.read(500_000)
    parser = PageText()
    parser.feed(content.decode('utf-8', errors='replace'))
    text = re.sub(r'\s+', ' ', ' '.join(parser.parts))[:15000]
    if not text:
        fail('官网无可读取文本')
    return final_url, text


def search_rss(terms):
    endpoint = 'https://www.bing.com/search?format=rss&q=' + urllib.parse.quote(terms)
    request = urllib.request.Request(endpoint, headers={'User-Agent': 'TradePilot/1.0'})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=15) as response:
        return response.read(500_000)
