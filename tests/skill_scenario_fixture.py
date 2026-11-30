"""Shared database fixture for executable business Skill scenarios."""

import tempfile
import unittest
from pathlib import Path

from database import connect
from skills.invoke import invoke_skill


PROFILE = {'supplier': 'Factory', 'product': 'Industrial belt',
           'application': 'Conveying', 'countries': ['Germany'],
           'industries': ['Machinery'], 'roles': ['Buyer']}


class SkillScenario(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = connect(str(Path(self.temp.name) / 'scenario.db'))
        self.sequence = 0

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def invoke(self, skill, operation, **kwargs):
        self.sequence += 1
        return invoke_skill(self.db, {'schema_version': '1.0',
            'task_id': f'scenario-{self.sequence}', 'skill_name': skill,
            'data': {'operation': operation, **kwargs}, 'references': [],
            'approval_required': True})

    def icp(self, approved=True):
        result = self.invoke('01-market-icp', 'icp-create', profile=PROFILE)
        identifier = result['data']['icp_id']
        if approved:
            self.invoke('01-market-icp', 'icp-approve', id=identifier, reviewer='Human')
        return identifier

    def company(self):
        icp_id = self.icp()
        result = self.invoke('02-prospect-discovery', 'discover', icp_id=icp_id,
            candidates=[{'name': 'Example GmbH', 'country': 'Germany',
                         'website': 'https://example.org', 'source_url': 'https://example.org',
                         'industry': 'Machinery'}])
        return result['data']['items'][0]['company_id']
