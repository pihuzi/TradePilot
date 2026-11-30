"""S3-14: important claims require independent, reviewed support."""

from tests.skill_scenario_fixture import SkillScenario


class CrossValidationTests(SkillScenario):
    def evidence(self, company_id, url, status='observed'):
        return self.invoke('03-prospect-research', 'evidence-add', company_id=company_id,
            evidence={'claim': 'Makes PU belts', 'excerpt': f'PU belts at {url}',
                      'source_url': url, 'source_type': 'public_web',
                      'status': status})['data']['evidence_id']

    def test_two_independent_verified_sources_corroborate_claim(self):
        company_id = self.company()
        first = self.evidence(company_id, 'https://example.org/products')
        second = self.evidence(company_id, 'https://association.example.net/member')
        for identifier in (first, second):
            self.invoke('03-prospect-research', 'evidence-verify', id=identifier,
                        reviewer='Human')
        result = self.invoke('03-prospect-research', 'cross-validate',
                             company_id=company_id, claim='Makes PU belts')
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['data']['decision'], 'corroborated')
        self.assertEqual(result['data']['independent_verified_sources'], 2)
        self.assertEqual(set(result['data']['supporting_evidence_ids']), {first, second})

    def test_two_pages_on_same_domain_are_not_independent(self):
        company_id = self.company()
        for url in ('https://example.org/products', 'https://example.org/about'):
            identifier = self.evidence(company_id, url)
            self.invoke('03-prospect-research', 'evidence-verify', id=identifier,
                        reviewer='Human')
        result = self.invoke('03-prospect-research', 'cross-validate',
                             company_id=company_id, claim='Makes PU belts')
        self.assertEqual(result['data']['decision'], 'needs_independent_source')

    def test_contradiction_and_unknown_are_reported_separately(self):
        company_id = self.company()
        support = self.evidence(company_id, 'https://example.org/products')
        contradiction = self.evidence(company_id, 'https://directory.example.net/notice',
                                      status='contradicted')
        unknown = self.evidence(company_id, 'https://other.example.net/profile',
                                status='unknown')
        result = self.invoke('03-prospect-research', 'cross-validate',
                             company_id=company_id, claim='Makes PU belts')
        self.assertEqual(result['data']['decision'], 'conflicted_pending_review')
        self.assertEqual(result['data']['supporting_evidence_ids'], [support])
        self.assertEqual(result['data']['contradicting_evidence_ids'], [contradiction])
        self.assertEqual(result['data']['unknown_evidence_ids'], [unknown])


if __name__ == '__main__':
    import unittest
    unittest.main()
