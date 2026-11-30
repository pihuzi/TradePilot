"""S3-10: bounded discovery of relevant pages within one company domain."""

import unittest

from providers.page_discovery import discover_pages


class PageDiscoveryTests(unittest.TestCase):
    def test_finds_about_products_and_nested_applications(self):
        pages = {
            'https://example.org': '<a href="/about">About</a><a href="/products">Products</a><a href="https://other.org/jobs">Other</a>',
            'https://example.org/about': '<h1>About us</h1>',
            'https://example.org/products': '<a href="/applications">Applications</a>',
            'https://example.org/applications': '<h1>Applications</h1>',
        }
        visited = list(discover_pages('https://example.org', pages.__getitem__, max_pages=4))
        self.assertEqual([page['url'] for page in visited], [
            'https://example.org', 'https://example.org/about',
            'https://example.org/products', 'https://example.org/applications'])
        self.assertEqual([page['depth'] for page in visited], [0, 1, 1, 2])

    def test_deduplicates_fragments_and_stops_at_page_limit(self):
        pages = {'https://example.org': '<a href="/products#one">One</a><a href="/products#two">Two</a>',
                 'https://example.org/products': '<a href="/about">About</a>'}
        visited = list(discover_pages('https://example.org', pages.__getitem__, max_pages=2))
        self.assertEqual([page['url'] for page in visited],
                         ['https://example.org', 'https://example.org/products'])

    def test_rejects_invalid_page_limit(self):
        with self.assertRaises(ValueError):
            list(discover_pages('https://example.org', lambda url: '', max_pages=0))


if __name__ == '__main__':
    unittest.main()
