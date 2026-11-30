"""S3-11: classify company pages by path and prominent heading."""

import unittest

from providers.page_classifier import classify_page


class PageClassifierTests(unittest.TestCase):
    def test_path_categories_cover_business_page_types(self):
        cases = {
            'https://example.org/about': ('about', 'other'),
            'https://example.org/products': ('product', 'product'),
            'https://example.org/services': ('service', 'other'),
            'https://example.org/applications': ('application', 'industry'),
            'https://example.org/industries': ('industry', 'industry'),
            'https://example.org/facilities': ('manufacturing', 'process'),
            'https://example.org/equipment': ('equipment', 'equipment'),
            'https://example.org/news': ('news', 'other'),
            'https://example.org/careers': ('careers', 'hiring'),
            'https://example.org/suppliers': ('procurement', 'procurement'),
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                result = classify_page(url, '<h1>Welcome</h1>')
                self.assertEqual((result['page_type'], result['evidence_category']), expected)

    def test_heading_classifies_generic_path_and_unknown_stays_unknown(self):
        product = classify_page('https://example.org/en/overview',
                                '<html><title>Our products</title><h1>Products</h1></html>')
        self.assertEqual(product['page_type'], 'product')
        unknown = classify_page('https://example.org/en/overview', '<h1>Welcome</h1>')
        self.assertEqual(unknown['page_type'], 'unknown')
        self.assertEqual(unknown['evidence_category'], 'other')


if __name__ == '__main__':
    unittest.main()
