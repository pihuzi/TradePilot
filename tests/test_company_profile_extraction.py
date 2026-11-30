"""S3-12: structured profile fields retain their source and uncertainty."""

import unittest

from services.company_profile import extract_company_profile


class CompanyProfileExtractionTests(unittest.TestCase):
    def test_extracts_products_services_processes_equipment_and_industries(self):
        pages = [
            {'url': 'https://example.org/products', 'page_type': 'product',
             'html': '<h1>Products</h1><ul><li>PU conveyor belts</li><li>Roller belts</li></ul>'},
            {'url': 'https://example.org/services', 'page_type': 'service',
             'html': '<h1>Services</h1><ul><li>On-site installation</li></ul>'},
            {'url': 'https://example.org/manufacturing', 'page_type': 'manufacturing',
             'html': '<h1>Manufacturing</h1><ul><li>Extrusion</li></ul>'},
            {'url': 'https://example.org/equipment', 'page_type': 'equipment',
             'html': '<h1>Equipment</h1><ul><li>CNC cutting machine</li></ul>'},
            {'url': 'https://example.org/industries', 'page_type': 'industry',
             'html': '<h1>Industries</h1><ul><li>Packaging</li></ul>'},
        ]
        profile = extract_company_profile(pages, country='Germany')
        self.assertEqual([item['value'] for item in profile['products']],
                         ['PU conveyor belts', 'Roller belts'])
        self.assertEqual(profile['services'][0]['value'], 'On-site installation')
        self.assertEqual(profile['processes'][0]['value'], 'Extrusion')
        self.assertEqual(profile['equipment'][0]['value'], 'CNC cutting machine')
        self.assertEqual(profile['industries'][0]['value'], 'Packaging')
        self.assertEqual(profile['country']['value'], 'Germany')
        self.assertEqual(profile['products'][0]['source_url'], 'https://example.org/products')
        self.assertEqual(profile['products'][0]['status'], 'observed_unverified')

    def test_empty_or_generic_page_does_not_invent_products(self):
        profile = extract_company_profile([
            {'url': 'https://example.org/products', 'page_type': 'product',
             'html': '<h1>Products</h1><p>Welcome to our website.</p>'}], country=None)
        self.assertEqual(profile['products'], [])
        self.assertIsNone(profile['country'])


if __name__ == '__main__':
    unittest.main()
