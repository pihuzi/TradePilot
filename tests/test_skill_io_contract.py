import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from skills.io_contract import validate_envelope, output_to_input
from skills.skill_structure import BUSINESS_SKILLS


class SkillIOContract(unittest.TestCase):
    def test_every_skill_template_uses_common_contract(self):
        root = Path(__file__).resolve().parents[1] / 'skills'
        for skill in BUSINESS_SKILLS:
            for direction in ('input', 'output'):
                with self.subTest(skill=skill, direction=direction):
                    value = json.loads((root / skill / 'templates' / f'{direction}.json').read_text())
                    self.assertEqual(validate_envelope(value, direction), [])
                    self.assertEqual(value['skill_name'], skill)

    def test_output_can_become_next_skill_input(self):
        source = {'schema_version': '1.0', 'task_id': 'task-1',
                  'skill_name': BUSINESS_SKILLS[0], 'status': 'completed',
                  'created_at': '2026-11-30T00:00:00Z', 'data': {'icp_id': 7},
                  'references': [{'type': 'icp', 'id': '7'}], 'error': None}
        target = output_to_input(source, BUSINESS_SKILLS[1])
        self.assertEqual(validate_envelope(target, 'input'), [])
        self.assertEqual(target['data'], {'icp_id': 7})
        self.assertEqual(target['references'], source['references'])
        self.assertTrue(target['approval_required'])

    def test_invalid_envelopes_report_field_errors(self):
        self.assertTrue(any('task_id' in error for error in
                            validate_envelope({'schema_version': '1.0'}, 'input')))
        root = Path(__file__).resolve().parents[1] / 'skills'
        value = json.loads((root / BUSINESS_SKILLS[0] / 'templates/output.json').read_text())
        value['status'] = 'made_up'
        self.assertTrue(any('status' in error for error in validate_envelope(value, 'output')))


if __name__ == '__main__':
    unittest.main()
