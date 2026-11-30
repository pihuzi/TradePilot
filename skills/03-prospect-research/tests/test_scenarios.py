from tests.skill_scenario_fixture import SkillScenario


class ResearchScenarios(SkillScenario):
    def test_research_output_contains_sourced_structured_product(self):
        from providers.research import research_website
        company_id = self.company()
        pages = {'https://example.org': '<a href="/products">Products</a>',
                 'https://example.org/products': '<h1>Products</h1><ul><li>PU conveyor belts</li></ul>'}
        result = research_website(self.db, company_id, fetcher=lambda url: pages[url])
        self.assertEqual(result['profile']['products'][0]['value'], 'PU conveyor belts')
        self.assertEqual(result['profile']['products'][0]['source_url'],
                         'https://example.org/products')

    def test_research_crawls_multiple_pages_with_unverified_evidence(self):
        from providers.research import research_website
        company_id = self.company()
        pages = {
            'https://example.org': '<a href="/products">Products</a><a href="/applications">Applications</a><a href="https://other.org">Other</a>',
            'https://example.org/products': '<h1>Products</h1><p>We make PU conveyor belts.</p>',
            'https://example.org/applications': '<h1>Applications</h1><p>Used in industrial conveying.</p>'}
        result = research_website(self.db, company_id, fetcher=lambda url: pages[url])
        self.assertEqual(len(result['pages']), 3)
        self.assertEqual({page['category'] for page in result['pages']}, {'other', 'product', 'industry'})
        self.assertEqual(result['qualification']['decision'], 'researching')
        self.assertEqual(self.db.execute("SELECT count(*) FROM evidence_records WHERE verification='unverified' AND source_type='official_website'").fetchone()[0], 2)

    def test_explicit_negative_statement_is_preserved_as_contradiction(self):
        from providers.research import research_website
        company_id = self.company()
        pages = {'https://example.org': '<a href="/products">Products</a>',
                 'https://example.org/products': '<p>We do not manufacture PU conveyor belts.</p>'}
        result = research_website(self.db, company_id, fetcher=lambda url: pages[url])
        self.assertTrue(result['negative_evidence'])
        record = self.db.execute("SELECT status,verification FROM evidence_records WHERE status='contradicted'").fetchone()
        self.assertEqual(tuple(record), ('contradicted', 'unverified'))

    def test_normal_records_unverified_evidence(self):
        company_id = self.company()
        result = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Conveyors', 'excerpt': 'We make conveyors',
                      'source_url': 'https://example.org/products'})
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['data']['verification'], 'unverified')

    def test_exception_inference_cannot_be_verified_as_fact(self):
        company_id = self.company()
        evidence = self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Likely buyer', 'excerpt': 'Possible purchasing role',
                      'source_url': 'https://example.org/about', 'status': 'inferred'})
        result = self.invoke('03-prospect-research', 'evidence-verify',
                             id=evidence['data']['evidence_id'], reviewer='Human')
        self.assertEqual(result['status'], 'failed')

    def test_boundary_discovery_only_is_not_qualified(self):
        result = self.invoke('03-prospect-research', 'assess', company_id=self.company())
        self.assertEqual(result['data']['decision'], 'researching')
